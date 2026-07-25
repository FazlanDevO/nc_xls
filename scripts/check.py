import sys
import os
import time
import pandas as pd
import paramiko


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



def run_nc_test(jump_ssh, source, user, password, dest, port):

    result = ""

    try:

        shell = jump_ssh.invoke_shell()

        time.sleep(1)

        # SSH from jumphost to source
        shell.send(
            f"ssh {user}@{source}\n"
        )

        time.sleep(2)

        output = shell.recv(65535).decode()


        # Accept SSH fingerprint
        if "yes/no" in output:
            shell.send("yes\n")
            time.sleep(1)


        # Password prompt
        if "password" in output.lower():
            shell.send(password + "\n")
            time.sleep(3)


        # Run nc
        cmd = f"nc -zvw5 {dest} {port}\n"

        shell.send(cmd)

        time.sleep(3)

        result = shell.recv(65535).decode()


        shell.send("exit\n")


        if (
            "succeeded" in result.lower()
            or "open" in result.lower()
        ):
            status = "SUCCESS"

        else:
            status = "FAILED"


    except Exception as e:

        status = "ERROR"
        result = str(e)


    return status, result.strip()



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


print(f"Input : {INPUT_FILE}")


df = pd.read_excel(INPUT_FILE)



# Connect jump host

print(
    f"Connecting to jumphost {JUMP_HOST}"
)


jump_ssh = ssh_connect(
    JUMP_HOST,
    JUMP_USER,
    JUMP_PASS
)



results = []


for index, row in df.iterrows():


    # Split multiple IPs in same cell

    sources = str(row["SourceHost"]).splitlines()

    destinations = str(row["DestinationIP"]).splitlines()

    urgrow = str(row["Row"]).strip()

    user = str(row["user"]).strip()

    password = str(row["pass"]).strip()

    port = str(row["Port"]).strip()



    for source in sources:

        source = source.strip()


        if not source:
            continue


        for dest in destinations:

            dest = dest.strip()


            if not dest:
                continue


            print(
                f"Testing {source} -> {dest}:{port}"
            )


            status, output = run_nc_test(
                jump_ssh,
                source,
                user,
                password,
                dest,
                port
            )


            results.append({

                "SourceHost": source,

                "DestinationIP": dest,

                "Port": port,

                "Status": status,

                "Output": output,

                "Row": urgrow

            })



jump_ssh.close()



# Save result

result_df = pd.DataFrame(results)


result_df.to_excel(
    OUTPUT_FILE,
    index=False
)


print(
    f"Completed. Result saved: {OUTPUT_FILE}"
)
