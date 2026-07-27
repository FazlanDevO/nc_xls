import sys
import os
import time
import pandas as pd
import paramiko
from collections import defaultdict


# ==========================
# Jumphost Configuration
# ==========================

JUMP_HOST = "10.19.135.3"
JUMP_USER = "xl242103"
JUMP_PASS = "password123"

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



def read_output(shell, wait=2):

    time.sleep(wait)

    output = ""

    while shell.recv_ready():

        output += shell.recv(65535).decode()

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



def run_nc(shell, destination, port):

    cmd = (
        f"nc -zvw 2 "
        f"{destination} "
        f"{port}\n"
    )

    shell.send(cmd)


    output = read_output(shell, 3)


    if (
        "succeeded" in output.lower()
        or "open" in output.lower()
    ):

        status = "SUCCESS"

    else:

        status = "FAILED"


    return status, output.strip()


def clean_string(val):
    illegal_chars = re.compile(r"[\x00-\x08\x0b-\x0c\x0e-\x1f]")
    if isinstance(val, str):
        return illegal_chars.sub("", val)
    return val

# ==========================
# Main
# ==========================


if len(sys.argv) < 2:

    print(
        "Usage: python ssh_nc_check.py <input_excel>"
    )

    sys.exit(1)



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


print(
    "Connecting to jumphost..."
)


jump_ssh = ssh_connect(
    JUMP_HOST,
    JUMP_USER,
    JUMP_PASS
)



results = []



# =====================================
# Login once per SourceHost
# =====================================


for source, tests in source_tests.items():


    print(
        f"\nConnecting source: {source}"
    )


    first = tests[0]


    shell = jump_ssh.invoke_shell()


    try:


        login_source(
            shell,
            source,
            first["user"],
            first["password"]
        )



        for test in tests:


            print(
                f"  nc {test['destination']}:{test['port']}"
            )


            status, output = run_nc(

                shell,

                test["destination"],

                test["port"]


            )



            results.append({

                "SourceHost": source,

                "DestinationIP": test["destination"],

                "Port": test["port"],

                "Status": status,

                "Output": output,

                "urgRow": test["urgrow"]

            })



        # Logout source server

        shell.send("exit\n")

        read_output(shell,1)



    except Exception as e:


        results.append({

            "SourceHost": source,

            "DestinationIP": "",

            "Port": "",

            "Status": "ERROR",

            "Output": str(e),

            "urgRow": test["urgrow"]

        })



jump_ssh.close()



# =====================================
# Save result
# =====================================


result_df = pd.DataFrame(results)

result_df = result_df(clean_string)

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
