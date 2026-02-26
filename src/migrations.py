from pathlib import Path
from dotenv import load_dotenv
import psycopg
import os


load_dotenv()


def main():
    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        raise RuntimeError("DATABASE_URL não definida")

    base_dir = Path(__file__).resolve().parent
    sql_path = Path("db/apeiron.sql")

    if not sql_path.exists():
        raise FileNotFoundError(sql_path)

    sql = sql_path.read_text(encoding="utf-8")

    with psycopg.connect(dsn) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(sql)

    print("[DB] [MIGRATION] MIGRAÇÃO EXECUTADA COM SUCESSO")


if __name__ == "__main__":
    main()
