# Star-Bridge 🌟🌉

> "A bridge to the stars."

**Star-Bridge** is a platform-independent connectivity suite designed to turn any Android device into a secure, persistent **Hub** in a Star Topology network. It manages the physical link (USB/Bluetooth), orchestrates services, and abstracts the network layer so your applications don't have to.

## Components

The repository contains three core pillars:

### 1. The Bridge (Client)
*   **File**: `ssh_admin_connection.py`
*   **Role**: Runs on your Laptop/Console.
*   **Function**: 
    *   Automatically detects the optimal path to the Hub (USB > Bluetooth).
    *   Establishes secure SSH tunnels.
    *   Mounts the Hub's filesystem locally via SSHFS.
    *   Self-heals connection drops ("Cable Pull" resilience).

### 2. The Star (Server Orchestrator)
*   **File**: `hub_manager.py`
*   **Role**: Runs on the Hub (Android/Termux).
*   **Function**:
    *   Replaces fragile boot scripts.
    *   Manages the lifecycle of `sshd`, `auth-server`, and `web-server`.
    *   Handles Android wake-locks to keep the star burning.

### 3. The Ether (Network Drivers)
*   **File**: `network.py` (Library)
*   **Role**: Infrastructure Abstraction.
*   **Function**:
    *   Implements the **Driver Pattern** (`TermuxDriver`, `GenericDriver`).
    *   Allows your code to ask "Is the peer trusted?" without knowing if it's running on a phone, a Pi, or a cloud VM.

## Usage

### On the Laptop (The Bridge)
```bash
# Connect to your Star
./ssh_admin_connection.py
```

### On the Phone (The Star)
Ensure `hub_manager.py` is placed in `~` and triggered by your boot process (or manually):
```bash
python3 hub_manager.py
```

## Philosophy
This project abstracts the "messy reality" of physical connections (changing IPs, flaking cables, strict Android permissions) into a stable, persistent concept. Your application logic should never know that the IP changed—it just knows the Bridge is up.
