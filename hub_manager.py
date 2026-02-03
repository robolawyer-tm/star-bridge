#!/usr/bin/env python3
"""
hub_manager.py - Cross-platform service orchestrator for the Secret Server Hub.
Replaces platform-specific shell boot scripts with documented, portable logic.
"""

import subprocess
import time
import os
import sys
from pathlib import Path

# --- Configuration ---
HOME = Path.home()
SERVICES = [
    {
        "name": "sshd",
        "command": "sshd",
        "platform_only": "/data/data/com.termux", # Only run if Termux detected
        "delay": 2
    },
    {
        "name": "auth-server",
        "cwd": HOME / "auth-server",
        "command": f"{sys.executable} auth_server.py",
        "log": HOME / "auth_boot.log",
        "delay": 2
    },
    {
        "name": "web-server",
        "cwd": HOME / "secret-server",
        "command": "./start_server.sh", # Default to its internal starter
        "log": HOME / "web_boot.log"
    }
]

def log(msg):
    timestamp = time.strftime('%Y-%m-%d %H:%M:%S')
    print(f"[{timestamp}] {msg}")
    with open(HOME / "hub_manager.log", "a") as f:
        f.write(f"[{timestamp}] {msg}\n")

def start_service(service):
    # Check platform constraint
    if "platform_only" in service:
        if not os.path.exists(service["platform_only"]):
            return # Skip

    log(f"Starting {service['name']}...")
    
    cwd = service.get("cwd", os.getcwd())
    cmd = service["command"]
    
    # Prepare logs
    log_file = service.get("log")
    if log_file:
        f_out = open(log_file, "a")
    else:
        f_out = subprocess.DEVNULL

    try:
        # Start detached
        subprocess.Popen(
            cmd,
            shell=True,
            cwd=cwd,
            stdout=f_out,
            stderr=subprocess.STDOUT,
            start_new_session=True
        )
        if "delay" in service:
            time.sleep(service["delay"])
    except Exception as e:
        log(f"✗ Failed to start {service['name']}: {e}")

def main():
    log("=== HUB MANAGER STARTUP ===")
    
    # 1. Platform Specific: Wake Lock
    if os.path.exists("/data/data/com.termux"):
        subprocess.run(["termux-wake-lock"], check=False)
        log("Applied Termux wake lock")

    # 2. Sequential Service Launch
    for svc in SERVICES:
        start_service(svc)
        
    log("All services triggered. Hub is active.")

if __name__ == "__main__":
    main()
