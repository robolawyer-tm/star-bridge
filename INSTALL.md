# Star Hub: Clean Installation Walkthrough

This guide details the exact steps to turn a fresh Android phone (running Termux + SSHD) into a **Star Bridge Hub**.

**Assumption:**
1.  **Phone**: Android Device with Termux installed. `sshd` is running. You can `ssh` into it.
2.  **Laptop**: Linux machine. Has Git installed. No other modifications required.

---

## Phase 1: The Inventory (What goes on the Phone?)

To make the "Star" work, we need to add the following to the phone:

### 1. System Packages (APT)
The phone needs these foundational tools:
*   `python`: To run the Core Engine (Flask/Auth/Hub Manager).
*   `iproute2`: For `ip` command (networking detection).
*   `termux-api`: For hardware access (Battery, Wifi info).
*   `openssh`: (Already there, but critical).

### 2. Python Libraries (PIP)
The "Secret Server" and "Hub Manager" run on Python.
*   `flask`: The web server framework.
*   `cryptography`: For encryption (Fernet/PBKDF2).
*   `requests`: For internal health checks.

### 3. Filesystem Modifications
We need to create specific directories and files:
*   `~/.termux/boot/start-all`: **(CRITICAL)** The script that runs when the phone boots.
*   `~/secret-server/`: The code repository.
*   `~/auth-server/`: The authentication micro-service.
*   `~/star-bridge/`: The connectivity logic (`hub_manager.py`).

---

## Phase 2: The Step-by-Step Install

We will perform all these steps **from the Laptop** using the Bridge connection.

### Step 1: Establish the Hardline
Connect the phone via USB.
```bash
# On Laptop
# This requires NO installation on the laptop, just this script.
./ssh_admin_connection.py
```
*Goal: Get the drive mounted at `~/secret-server/android_mnt`.*

### Step 2: Provision the Environment
Now we use the **Terminal** on the Laptop to run commands **on the Phone** (via SSH).

```bash
# 1. Update Repos
ssh phone "pkg update -y && pkg upgrade -y"

# 2. Install Dependencies
ssh phone "pkg install -y python iproute2 termux-api termux-services"

# 3. Install Python Libraries
ssh phone "pip install flask cryptography requests"
```

### Step 3: Deploy the Code
We simply copy the files from our "Repository" on the laptop to the mounted phone.

```bash
# Copy the Codebase
cp -r ~/your-local-repo/secret-server ~/secret-server/android_mnt/
cp -r ~/your-local-repo/auth-server   ~/secret-server/android_mnt/
cp -r ~/your-local-repo/star-bridge   ~/secret-server/android_mnt/
```

### Step 4: Configure the Boot Process
We need to tell Termux to run our manager when it wakes up.

1.  **Install Termux-Boot** app on Android (from F-Droid/Play Store).
2.  **Create the hook:**
    ```bash
    # Create the directory
    ssh phone "mkdir -p ~/.termux/boot"
    
    # Write the script
    echo '#!/data/data/com.termux/files/usr/bin/sh
    termux-wake-lock
    sshd
    python ~/star-bridge/hub_manager.py &
    ' > ~/secret-server/android_mnt/.termux/boot/start-hub
    
    # Make executable
    ssh phone "chmod +x ~/.termux/boot/start-hub"
    ```

### Step 5: Reboot & Verify
1.  Reboot the Phone.
2.  Wait 30 seconds.
3.  Run `./ssh_admin_connection.py` on the Laptop.
    *   It should auto-connect.
    *   The Web Server (`localhost:5001`) should be active.
    *   The Auth Server (`localhost:8080`) should be active.

---

## Phase 3: Client Modifications (Laptop)
**None.** 
Zero. Zilch. 

The Laptop is treated as an "Ephemeral Client." You can delete the `~/star-bridge` folder, walk away, come back to a different laptop, `git clone` it again, and connect immediately. The intelligence lives in the Star (Phone).
