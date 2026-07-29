import sys
import os
import time
import pandas as pd
import paramiko
from collections import defaultdict
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock

excel_lock = Lock()
results_lock = Lock()

# ==========================
# Configurations
# ==========================

JUMP_HOST = "10.19.135.3"
JUMP_USER = "xl242103"
JUMP_PASS = "xl242103"
MAX_WORKERS = 10
illegal_chars = re.compile(r"[\x00-\x08\x0B-\x0C\x0E-\x1F\x7F]")
ansi_escape = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")

# ==========================

def ssh_connect(host, user, password):

    ssh = paramiko.SSHClient()

    ssh.set_missing_host_key_policy(
        paramiko.AutoAddPolicy()
    )

    ssh.connect(
        hostname=host,
        username=user,
        password=password,
        look_for_keys=False,
        allow_agent=False,
        timeout=10
    )

    return ssh



def read_output(shell, timeout=5):

    output = ""
    end_time = time.time() + timeout

    while time.time() < end_time:

        if shell.recv_ready():

            output += shell.recv(65535).decode(errors="ignore")

            # Reset timeout whenever new data arrives
            end_time = time.time() + 1

        else:
            time.sleep(0.2)

    return output



def login_source(shell, source, user, password):

    shell.send(
        f"ssh {user}@{source}\n"
    )

    output = read_output(shell, 2)


    # Accept SSH fingerprint

    if "yes/no" in output.lower():

        shell.send("yes\n")

        output += read_output(shell, 1)



    # Password

    if "password" in output.lower():

        shell.send(
            password + "\n"
        )

        output += read_output(shell, 3)


    return output



def clean_output(val):
    if isinstance(val, str):
        # Remove terminal ANSI escape codes
        val = ansi_escape.sub("", val)

        # Remove illegal Excel XML characters
        val = illegal_chars.sub("", val)

        # Normalize line endings
        val = val.replace("\r", "").replace("\n", "\n")

        return val.strip()

    return val

def run_nc(shell, destination, port):

    cmd = (
        f"nc -zvw 2 "
        f"{destination} "
        f"{port}\n"
    )

    shell.send(cmd)


    output = read_output(shell, 3)
    output = clean_output(output)

    if (
        "succeeded" in output.lower()
        or "open" in output.lower()
    ):

        status = "SUCCESS"

    else:

        status = "FAILED"


    return status, output.strip()


# ==========================
# Main
# ==========================


if len(sys.argv) < 2:

    print(
        "Usage: python ssh_nc_check.py <input_excel>"
    )

    sys.exit(1)
    
ROW_PICK = 0
try:
    ROW_PICK = sys.argv[2]
except IndexError:
    print("No row number provided, running all")


INPUT_FILE = sys.argv[1]


if not os.path.exists(INPUT_FILE):

    print(
        f"File not found: {INPUT_FILE}"
    )

    sys.exit(1)



OUTPUT_FILE = (
    os.path.splitext(INPUT_FILE)[0]
    + "_result.xlsx"
)



print(
    f"Reading input: {INPUT_FILE}"
)



df = pd.read_excel(INPUT_FILE)



# =====================================
# Group tests by SourceHost
# =====================================


source_tests = defaultdict(list)


for _, row in df.iterrows():

    urgrow = str(row["Row"]).strip()

    sources = (
        str(row["SourceHost"])
        .splitlines()
    )


    destinations = (
        str(row["DestinationIP"])
        .splitlines()
    )


    user = str(row["user"]).strip()

    password = str(row["pass"]).strip()

    port = str(row["Port"]).strip()
    
    if ROW_PICK == 0:
        pass
    elif ROW_PICK != urgrow:
        continue
    else:
        pass


    for source in sources:

        source = source.strip()


        if not source:
            continue



        for destination in destinations:

            destination = destination.strip()


            if not destination:
                continue



            source_tests[source].append({

                "destination": destination,

                "port": port,

                "user": user,

                "password": password,

                "urgrow": urgrow

            })



print(
    f"Total source servers: {len(source_tests)}"
)



# =====================================
# Connect Jumphost
# =====================================


results = []


def process_source(source, tests):

    local_results = []

    jump_ssh = None

    try:

        print(f"[{source}] Connecting to jumphost...")

        jump_ssh = ssh_connect(
            JUMP_HOST,
            JUMP_USER,
            JUMP_PASS
        )

        shell = jump_ssh.invoke_shell()

        first = tests[0]

        login_source(
            shell,
            source,
            first["user"],
            first["password"]
        )

        print(f"[{source}] Login successful")

        for test in tests:

            print(
                f"[{source}] nc {test['destination']}:{test['port']}"
            )

            status, output = run_nc(
                shell,
                test["destination"],
                test["port"]
            )

            local_results.append({
                "SourceHost": source,
                "DestinationIP": test["destination"],
                "Port": test["port"],
                "Status": status,
                "Output": output,
                "urgRow": test["urgrow"]
            })

        shell.send("exit\n")
        read_output(shell, 1)

    except Exception as e:

        local_results.append({
            "SourceHost": source,
            "DestinationIP": "",
            "Port": "",
            "Status": "ERROR",
            "Output": str(e),
            "urgRow": tests[0]["urgrow"]
        })

    finally:

        if jump_ssh:
            jump_ssh.close()
    
    if ROW_PICK != 0:

        with results_lock:
            results.extend(local_results)

            result_df = pd.DataFrame(results)
        

            OUTPUT_FILE_prog = (
                os.path.splitext(INPUT_FILE)[0]
            + "tmp_Progressive.xlsx"
            )

            with excel_lock:
                result_df.to_excel(
                    OUTPUT_FILE_prog,
                    index=False
                )

    print(f"[{source}] Completed")

    return True

# =====================================
# Multi Thread
# =====================================


with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:

    futures = [
        executor.submit(process_source, source, tests)
        for source, tests in source_tests.items()
    ]

    for future in as_completed(futures):
        future.result()
        

# =====================================
# Save result
# =====================================


result_df = pd.DataFrame(results)

result_df.to_excel(

    OUTPUT_FILE,

    index=False

)



print(
    "\nCompleted."
)

print(
    f"Result saved: {OUTPUT_FILE}"
)
