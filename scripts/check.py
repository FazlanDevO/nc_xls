import pandas as pd
import paramiko
import time

# ==========================
# Configuration
# ==========================
JUMP_HOST = "10.19.135.3"
JUMP_USER = "xl242103"
JUMP_PASS = "password123"

SOURCE_USER = ""
SOURCE_PASS = ""

INPUT_FILE = "conn_check.xlsx"
OUTPUT_FILE = "nc_results.xlsx"

# ==========================

df = pd.read_excel(INPUT_FILE)

client = paramiko.SSHClient()
client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

print(f"Connecting to Jump Host {JUMP_HOST}...")

client.connect(
    hostname=JUMP_HOST,
    username=JUMP_USER,
    password=JUMP_PASS,
    look_for_keys=False,
    allow_agent=False
)

results = []

for _, row in df.iterrows():

    source = str(row["SourceHost"]).strip()
    so_user = str(row["user"]).strip()
    so_pass = str(row["pass"]).strip()
    dst_ip = str(row["DestinationIP"]).strip()
    dst_port = str(row["DestinationPort"]).strip()

    print(f"{source} -> {dst_ip}:{dst_port}")

    shell = client.invoke_shell()

    shell.send(f"ssh {so_user}@{source}\n")
    time.sleep(2)

    output = shell.recv(65535).decode()

    if "yes/no" in output:
        shell.send("yes\n")
        time.sleep(1)
        output += shell.recv(65535).decode()

    if "password" in output.lower():
        shell.send(so_pass + "\n")
        time.sleep(2)

    shell.send(f"nc -zvw 3 {dst_ip} {dst_port}\n")
    time.sleep(2)

    output = shell.recv(65535).decode()

    shell.send("exit\n")
    time.sleep(1)

    status = "SUCCESS"

    if "succeeded" in output.lower():
        status = "SUCCESS"
    elif "open" in output.lower():
        status = "SUCCESS"
    else:
        status = "FAILED"

    results.append({
        "Source": source,
        "Destination": dst_ip,
        "Port": dst_port,
        "Status": status,
        "Output": output
    })

client.close()

pd.DataFrame(results).to_excel(OUTPUT_FILE, index=False)

print("Done.")
