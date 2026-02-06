#!/data/data/com.termux/files/usr/bin/python
"""
auth_server.py - Admin pairing and connection server for Termux

Handles:
- Admin pairing requests from laptop
- W3M-based approval UI
- SSHD status checking/starting
- Connection info delivery
"""

from flask import Flask, request, jsonify, Response
import subprocess
import os
import socket
import time
import threading

app = Flask(__name__)

# Global state
pending_request = None
approval_status = None


def get_termux_user():
    """Get the current Termux username"""
    try:
        result = subprocess.run(['whoami'], capture_output=True, text=True, check=True)
        return result.stdout.strip()
    except:
        return "u0_a338"  # Fallback default


def is_sshd_running():
    """Check if sshd is running"""
    try:
        result = subprocess.run(['pgrep', '-x', 'sshd'], capture_output=True)
        return result.returncode == 0
    except:
        return False


def start_sshd():
    """Start sshd if not running"""
    if not is_sshd_running():
        try:
            subprocess.run(['sshd'], check=False)
            time.sleep(1)  # Give it a moment to start
            return is_sshd_running()
        except:
            return False
    return True


def launch_w3m():
    """Launch w3m browser to show approval UI"""
    try:
        # Launch w3m in background, pointing to approval page
        subprocess.Popen(['w3m', 'http://localhost:8080/admin/pair'])
    except Exception as e:
        print(f"[!] Could not launch w3m: {e}")
        print("[*] Manual approval: Open browser to http://localhost:8080/admin/pair")


@app.route('/admin/request-pair', methods=['POST'])
def request_pair():
    """Laptop requests pairing - triggers approval UI"""
    global pending_request, approval_status
    
    data = request.json or {}
    laptop_ip = request.remote_addr
    hostname = data.get('hostname', 'unknown')
    
    print(f"\n[*] PAIRING REQUEST from {laptop_ip} ({hostname})")
    
    # Ensure sshd is running
    sshd_ok = start_sshd()
    if not sshd_ok:
        return jsonify({
            'status': 'error',
            'message': 'Could not start sshd'
        }), 500
    
    # Store pending request
    pending_request = {
        'laptop_ip': laptop_ip,
        'hostname': hostname,
        'timestamp': time.time()
    }
    approval_status = None
    
    # Launch w3m for approval
    launch_w3m()
    
    # Wait for approval (with timeout)
    timeout = 300  # 5 minutes
    start_time = time.time()
    
    while approval_status is None:
        if time.time() - start_time > timeout:
            pending_request = None
            return jsonify({
                'status': 'timeout',
                'message': 'Approval timeout'
            }), 408
        time.sleep(0.5)
    
    # Return result
    if approval_status == 'approved':
        return jsonify({
            'status': 'approved',
            'termux_user': get_termux_user(),
            'ssh_port': 8022,
            'home_path': os.path.expanduser('~'),
            'sshd_running': is_sshd_running()
        })
    else:
        return jsonify({
            'status': 'denied',
            'message': 'Pairing denied by user'
        }), 403


@app.route('/admin/pair', methods=['GET'])
def show_pair_ui():
    """Display approval UI (w3m-friendly)"""
    global pending_request
    
    if not pending_request:
        html = """
        <!DOCTYPE html>
        <html>
        <head><title>No Pending Request</title></head>
        <body>
            <h1>No Pairing Request</h1>
            <p>No devices are waiting for approval.</p>
        </body>
        </html>
        """
        return Response(html, mimetype='text/html')
    
    laptop_ip = pending_request['laptop_ip']
    hostname = pending_request['hostname']
    
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Admin Pairing Request</title>
        <style>
            body {{ font-family: monospace; margin: 20px; }}
            .box {{ border: 2px solid #333; padding: 20px; max-width: 600px; }}
            h1 {{ color: #0066cc; }}
            .info {{ background: #f0f0f0; padding: 10px; margin: 10px 0; }}
            button {{ padding: 10px 20px; margin: 10px 5px; font-size: 16px; cursor: pointer; }}
            .approve {{ background: #4CAF50; color: white; border: none; }}
            .deny {{ background: #f44336; color: white; border: none; }}
        </style>
    </head>
    <body>
        <div class="box">
            <h1>🔐 Admin Connection Request</h1>
            <div class="info">
                <strong>Device IP:</strong> {laptop_ip}<br>
                <strong>Hostname:</strong> {hostname}<br>
            </div>
            <p>Do you want to allow this device admin access?</p>
            <form action="/admin/approve" method="post" style="display: inline;">
                <button type="submit" class="approve">APPROVE</button>
            </form>
            <form action="/admin/deny" method="post" style="display: inline;">
                <button type="submit" class="deny">DENY</button>
            </form>
        </div>
    </body>
    </html>
    """
    return Response(html, mimetype='text/html')


@app.route('/admin/approve', methods=['POST'])
def approve():
    """User approved the pairing"""
    global approval_status, pending_request
    
    if not pending_request:
        return "No pending request", 400
    
    approval_status = 'approved'
    laptop_ip = pending_request['laptop_ip']
    
    print(f"[✓] APPROVED: {laptop_ip}")
    
    html = """
    <!DOCTYPE html>
    <html>
    <head><title>Approved</title></head>
    <body>
        <h1>✓ Device Approved</h1>
        <p>The laptop can now connect via SSH.</p>
        <p>You can close this window.</p>
    </body>
    </html>
    """
    return Response(html, mimetype='text/html')


@app.route('/admin/deny', methods=['POST'])
def deny():
    """User denied the pairing"""
    global approval_status, pending_request
    
    if not pending_request:
        return "No pending request", 400
    
    approval_status = 'denied'
    laptop_ip = pending_request['laptop_ip']
    
    print(f"[✗] DENIED: {laptop_ip}")
    
    html = """
    <!DOCTYPE html>
    <html>
    <head><title>Denied</title></head>
    <body>
        <h1>✗ Device Denied</h1>
        <p>The pairing request was rejected.</p>
        <p>You can close this window.</p>
    </body>
    </html>
    """
    return Response(html, mimetype='text/html')


@app.route('/admin/status', methods=['GET'])
def status():
    """Check server status"""
    return jsonify({
        'server': 'auth_server.py',
        'sshd_running': is_sshd_running(),
        'termux_user': get_termux_user(),
        'ssh_port': 8022
    })


if __name__ == '__main__':
    # Ensure sshd is running on startup
    print("[*] Starting auth_server.py")
    print(f"[*] Termux user: {get_termux_user()}")
    
    if start_sshd():
        print("[✓] SSHD is running")
    else:
        print("[!] WARNING: Could not start sshd")
    
    print("[*] Server starting on http://0.0.0.0:8080")
    print("[*] Waiting for pairing requests...")
    
    # Run Flask
    app.run(host='0.0.0.0', port=8080, debug=False)

