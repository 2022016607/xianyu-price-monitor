"""Start a project-owned MySQL instance. Never touches the system MySQL service."""
import argparse
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / ".runtime"
PORT = 3308


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mysql-bin", default=os.environ.get("MYSQL_BIN", ""))
    args = parser.parse_args()
    executable = shutil.which("mysqld") or shutil.which("mysql")
    bin_dir = Path(args.mysql_bin) if args.mysql_bin else (
        Path(executable).parent if executable else Path("E:/MySQL/MySQL Server 8.0/bin")
    )
    mysqld = bin_dir / ("mysqld.exe" if os.name == "nt" else "mysqld")
    if not mysqld.exists():
        raise SystemExit("MySQL not found. Pass --mysql-bin <MySQL bin directory>.")
    RUNTIME.mkdir(exist_ok=True)
    data = RUNTIME / "mysql-data"
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    if not (data / "mysql").exists():
        if data.exists() and any(data.iterdir()):
            raise SystemExit("Incomplete MySQL initialization. Preserve data and inspect .runtime/mysql-init.log.")
        with (RUNTIME / "mysql-init.log").open("w") as log:
            subprocess.run([
                str(mysqld), "--no-defaults", "--initialize-insecure",
                f"--basedir={bin_dir.parent}", f"--datadir={data}", "--console",
            ], stdout=log, stderr=log, check=True, creationflags=flags)
    root_file = RUNTIME / "mysql-root.txt"
    is_listening = False
    try:
        with socket.create_connection(("127.0.0.1", PORT), timeout=1):
            is_listening = True
    except OSError:
        pass
    if is_listening and not root_file.exists():
        raise SystemExit("Port 3308 occupied by an unrecognized server; no changes made.")
    if not is_listening:
        log = (RUNTIME / "mysql-console.log").open("a")
        process = subprocess.Popen([
            str(mysqld), "--no-defaults", f"--basedir={bin_dir.parent}",
            f"--datadir={data}", f"--port={PORT}", "--bind-address=127.0.0.1",
            "--mysqlx=OFF", "--innodb-buffer-pool-size=64M",
            f"--pid-file={RUNTIME / 'mysql.pid'}", "--console",
        ], stdout=log, stderr=log, creationflags=flags)
        log.close()
        for _ in range(60):
            if process.poll() is not None:
                raise SystemExit("MySQL stopped. See .runtime/mysql-console.log.")
            try:
                with socket.create_connection(("127.0.0.1", PORT), timeout=1):
                    break
            except OSError:
                time.sleep(1)
        else:
            raise SystemExit("MySQL start timed out.")

    import pymysql
    password = root_file.read_text().strip() if root_file.exists() else ""
    conn = pymysql.connect(host="127.0.0.1", port=PORT, user="root", password=password, autocommit=True)
    with conn.cursor() as cur:
        cur.execute("SELECT @@datadir")
        actual = Path(cur.fetchone()[0]).resolve()
        if actual != data.resolve():
            raise SystemExit("Server data directory does not belong to this project; stopped.")
        if not password:
            password = secrets.token_hex(24)
            cur.execute("ALTER USER 'root'@'localhost' IDENTIFIED BY %s", (password,))
            root_file.write_text(password)
        cur.execute("CREATE DATABASE IF NOT EXISTS campus_trade CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        env = ROOT / ".env"
        if not env.exists():
            app_password = secrets.token_hex(24)
            cur.execute("CREATE USER IF NOT EXISTS 'campus_app'@'127.0.0.1' IDENTIFIED BY %s", (app_password,))
            cur.execute("ALTER USER 'campus_app'@'127.0.0.1' IDENTIFIED BY %s", (app_password,))
            cur.execute("GRANT ALL PRIVILEGES ON campus_trade.* TO 'campus_app'@'127.0.0.1'")
            env.write_text(
                f"DATABASE_URL=mysql+pymysql://campus_app:{app_password}@127.0.0.1:{PORT}/campus_trade?charset=utf8mb4\n"
                f"SECRET_KEY={secrets.token_hex(32)}\n"
                "SCHOOL_EMAIL_SUFFIX=\nAPI_ORIGIN=http://127.0.0.1:8001\n"
            )
    conn.close()
    print("Project MySQL ready on 127.0.0.1:3308; system MySQL unchanged.")


if __name__ == "__main__":
    main()
