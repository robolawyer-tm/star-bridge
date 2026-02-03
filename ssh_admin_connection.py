#!/usr/bin/env python3
"""
ssh_admin_connection.py - Universal Phone-Hub Admin Console

This script manages the administrative link between the laptop and the Phone Hub.
It enforces a "Clean Slate" protocol: halting stale connections, resetting mounts,
and re-establishing all necessary tunnels for the Auth and Web servers.

COMPONENTS:
1. Connection Detection (USB prioritize > WiFi fallback)
2. Stale Resource Cleanup (SSHFS & Tunnels)
3. SSH & Tunnel Establishment
4. Modular Service Management
"""

import subprocess
import time
import os
import sys
import requests
import json
import signal
from pathlib import Path

# --- Configuration ---
SSID = "SM-A356W6589"  # Hotspot SSID fallback
CONFIG_DIR = Path.home() / ".config" / "termux-admin"
CONFIG_FILE = CONFIG_DIR / "connection.json"
PASSWORD_FILE = CONFIG_DIR / "wifi_password"
MOUNT_POINT = Path.home() / "secret-server" / "android_mnt"
PID_FILE = Path("/tmp/ssh_admin_connection.pid")

# --- State ---
tunnel_processes = {} # map of port -> process
mount_process = None

def check_single_instance():
    """Ensure only one instance of the script is running"""
    if PID_FILE.exists():
        try:
            old_pid = int(PID_FILE.read_text())
            # Check if process is still alive
            os.kill(old_pid, 0)
            print(f"✗ Error: Another instance (PID {old_pid}) is already running.")
            print(f"  Kill it or remove {PID_FILE} to continue.")
            sys.exit(1)
        except (OSError, ValueError):
            # Process is dead or PID file is corrupt
            PID_FILE.unlink()
    
    PID_FILE.write_text(str(os.getpid()))

def log(msg):
    """Print with timestamp for monitoring"""
    print(f"[{time.strftime('%H:%M:%S')}] {msg}")

def run_cmd(cmd, capture=True, check=True):
    """Execute shell command and return output"""
    try:
        if capture:
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, check=check)
            return result.stdout.strip()
        else:
            subprocess.run(cmd, shell=True, check=check)
            return None
    except subprocess.CalledProcessError as e:
        if check:
            raise
        return None

# --- Component: Cleanup & Reset ---

def halt_stale_connections():
    """Force-reset any leftover administrative links"""
    log("Enforcing 'Clean Slate' protocol...")
    
    # 1. Force Unmount SSHFS (Lazy + Kill processes if necessary)
    log(f"Resetting mount point: {MOUNT_POINT}")
    run_cmd(f"fusermount -uz {MOUNT_POINT}", check=False)
    time.sleep(0.5)
    run_cmd(f"fuser -k {MOUNT_POINT}", check=False)
    
    # 2. Cleanup stale SSH tunnels (looking for typical ports)
    # This keeps us from 'address already in use' errors
    for port in [5001, 8080]:
        log(f"Clearing stale tunnels on port {port}...")
        run_cmd(f"fuser -k {port}/tcp", check=False)

# --- Component: Connection Layer ---

def get_link_info():
    """Use nmcli to get accurate information about tethered links"""
    output = run_cmd("nmcli -t -f device,type,state dev", check=False)
    if not output:
        return []
    
    links = []
    for line in output.split('\n'):
        if not line: continue
        try:
            parts = line.rsplit(':', 2)
            if len(parts) != 3: continue
            dev, dev_type, state = parts
            dev = dev.replace('\\', '') # Remove escaping
            
            if state == 'connected' and dev_type in ['ethernet', 'bt']:
                # Use nmcli to find gateway for this specific device
                dev_info = run_cmd(f"nmcli device show {dev}", check=False)
                gw = None
                for info_line in dev_info.split('\n'):
                    if "IP4.GATEWAY" in info_line:
                        gw = info_line.split(':', 1)[1].strip()
                        break
                
                if gw and gw != "--" and gw != "0.0.0.0":
                    links.append({
                        'dev': dev,
                        'type': 'USB' if dev_type == 'ethernet' else 'Bluetooth',
                        'gw': gw
                    })
        except:
            continue
    return links

def connect_bluetooth():
    """Attempt to activate any paired Bluetooth network connections"""
    log("Scanning for paired Bluetooth hubs...")
    devices = run_cmd("nmcli -t -f device,type,state dev", check=False)
    for line in devices.split('\n'):
        if not line: continue
        try:
            parts = line.rsplit(':', 2)
            if len(parts) != 3: continue
            dev, dev_type, state = parts
            dev = dev.replace('\\', '')
            
            if dev_type == 'bt' and state != 'connected':
                log(f"Attempting to activate Bluetooth link: {dev}...")
                try:
                    run_cmd(f"nmcli device connect {dev}", capture=False, check=True)
                    # Give it a moment to get an IP
                    time.sleep(5)
                    return True
                except:
                    log(f"✗ Failed to connect to {dev}")
        except:
            continue
    return False

def discover_hub_ip():
    """Determine the active Hub IP using all available methods"""
    # 1. Check existing tethered links (USB Preferred)
    links = get_link_info()
    # Sort so USB (ethernet) is checked before Bluetooth if both are up
    links.sort(key=lambda x: x['type'], reverse=True) 
    
    for link in links:
        # Verify link is actually responsive
        if run_cmd(f"ping -c 1 -W 2 {link['gw']}", check=False) is not None:
            log(f"✓ Using active {link['type']} hub at {link['gw']}")
            return link['gw']
    
    # 2. Try to activate Bluetooth
    if connect_bluetooth():
        links = get_link_info()
        for link in links:
            if link['type'] == 'Bluetooth':
                 log(f"✓ Using activated Bluetooth hub at {link['gw']}")
                 return link['gw']
    
    # 3. Fallback to WiFi
    if connect_to_hotspot():
        phone_ip = run_cmd("ip route | grep default | awk '{print $3}' | head -n 1")
        if phone_ip:
            log(f"✓ Found WiFi hub at {phone_ip}")
            return phone_ip
            
    log("✗ No Phone Hub discovered.")
    log("  Check: 1) USB/Bluetooth tethering is enabled on phone.")
    log("         2) Bluetooth is paired with laptop.")
    return None

# --- Component: SSH & Filesystem ---

def ensure_ssh_ready(phone_ip, username):
    """Verify we can reach the Hub's SSH daemon"""
    log(f"Verifying SSH link to {phone_ip}...")
    cmd = f"ssh -q -o StrictHostKeyChecking=no -o PasswordAuthentication=no {username}@{phone_ip} -p 8022 'echo ok'"
    result = run_cmd(cmd, check=False)
    return result == "ok"

def establish_tunnel(phone_ip, username, local_port, remote_port):
    """Create a persistent SSH tunnel"""
    log(f"Establishing Tunnel: {local_port} -> localhost:{remote_port}")
    cmd = [
        'ssh', '-N', '-L', f'{local_port}:localhost:{remote_port}',
        '-o', 'StrictHostKeyChecking=no',
        '-o', 'LogLevel=ERROR',
        '-o', 'ServerAliveInterval=15',
        '-o', 'ServerAliveCountMax=3',
        f'{username}@{phone_ip}', '-p', '8022'
    ]
    proc = subprocess.Popen(cmd)
    time.sleep(1)
    if proc.poll() is None:
        tunnel_processes[local_port] = proc
        return True
    return False

def mount_sshfs(phone_ip, username):
    """Mount Hub filesystem with high-stability settings"""
    log(f"Mounting Phone Hub at {MOUNT_POINT}...")
    MOUNT_POINT.mkdir(parents=True, exist_ok=True)
    
    # Get current user/group IDs for correct mapping
    uid = os.getuid()
    gid = os.getgid()
    
    # High-stability and permission-fixing flags
    opts = [
        "StrictHostKeyChecking=no",
        "reconnect",
        "ServerAliveInterval=15",
        "ServerAliveCountMax=3",
        "max_read=4096",
        "max_write=4096",
        "cache=yes",
        "kernel_cache",
        "compression=yes",
        "entry_timeout=60",
        "attr_timeout=60",
        f"uid={uid}",
        f"gid={gid}",
        "idmap=user"
    ]
    opt_str = ",".join(opts)
    
    cmd = f"sshfs {username}@{phone_ip}:/data/data/com.termux/files/home {MOUNT_POINT} -p 8022 -o {opt_str}"
    
    try:
        run_cmd(cmd, capture=False)
        time.sleep(2)
        # Verify readability
        if os.path.ismount(MOUNT_POINT):
            if os.path.exists(f"{MOUNT_POINT}/auth-server"):
                log("✓ Hub Filesystem Mounted and Verified.")
                return True
            else:
                log("⚠ Mount exists but auth-server not found (weird path?)")
    except:
        pass
    
    log("✗ Mount failed.")
    return False

# --- Main Logic ---

def cleanup():
    """Graceful exit cleanup"""
    log("\nShutting down Admin Console...")
    for port, proc in tunnel_processes.items():
        proc.terminate()
        log(f"✓ Closed tunnel {port}")
    
    run_cmd(f"fusermount -uz {MOUNT_POINT}", check=False)
    log("✓ Unmounted Hub.")
    
    if PID_FILE.exists():
        PID_FILE.unlink()

def monitor_connection(username):
    """Monitor connection and migrate links if needed"""
    log("\nMonitoring connection (Ctrl+C to exit)...")
    
    current_ip = None
    
    while True:
        # Check if tunnels are alive
        tunnels_dead = False
        for port, proc in tunnel_processes.items():
            if proc.poll() is not None:
                tunnels_dead = True
                break
        
        # Check if mount is alive and readable
        mount_dead = not os.path.ismount(MOUNT_POINT) or not os.path.exists(f"{MOUNT_POINT}/auth-server")
        
        if tunnels_dead or mount_dead:
            log("⚠ Connection lost or degraded - attempting recovery...")
            
            # Clean up stale states
            halt_stale_connections()
            
            # Re-discover hub (could be a different link now)
            new_ip = discover_hub_ip()
            if new_ip:
                if ensure_ssh_ready(new_ip, username):
                    # Re-establish tunnels
                    for port in [5001, 8080]:
                        establish_tunnel(new_ip, username, port, port)
                    # Re-mount
                    if mount_sshfs(new_ip, username):
                        log(f"✓ Recovery successful using IP: {new_ip}")
                        current_ip = new_ip
                    else:
                        log("✗ Failed to re-mount during recovery.")
                else:
                    log("✗ Hub found but SSH not ready.")
            else:
                log("✗ Could not find Phone Hub for recovery. Waiting...")
        
        time.sleep(60) # Standard monitoring interval

def main():
    signal.signal(signal.SIGINT, lambda s, f: (cleanup(), sys.exit(0)))
    
    # Ensure only one admin console is active
    check_single_instance()
    
    log("=== Phone-Hub Admin Console v2.1 ===")
    
    # 0. Load config
    if not CONFIG_FILE.exists():
        log("✗ Config not found. Please ensure pairing is complete.")
        sys.exit(1)
    
    config = json.loads(CONFIG_FILE.read_text())
    username = config.get('termux_user')
    
    # 1. Initial link establishment
    halt_stale_connections()
    phone_ip = discover_hub_ip()
    if not phone_ip:
        log("✗ Initial discovery failed.")
        # We'll continue to the monitor loop anyway, it will keep retrying
    else:
        if ensure_ssh_ready(phone_ip, username):
            establish_tunnel(phone_ip, username, 5001, 5001)
            establish_tunnel(phone_ip, username, 8080, 8080)
            mount_sshfs(phone_ip, username)
            log("\n=== HUB CONNECTED ===")
            log(f"Web:  http://localhost:5001")
            log(f"Auth: http://localhost:8080")
            log(f"Data: {MOUNT_POINT}")
        else:
            log("✗ Initial SSH verification failed.")

    # 2. Enter monitor/recovery loop
    monitor_connection(username)

if __name__ == "__main__":
    main()
