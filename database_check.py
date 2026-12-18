import sys

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import app
from extensions import db


def main():
    try:
        with app.app_context(), db.engine.connect() as connection:
            version, database, charset, collation, authenticated_account = connection.execute(
                text(
                    "SELECT VERSION(), DATABASE(), "
                    "@@character_set_database, @@collation_database, CURRENT_USER()"
                )
            ).one()
            engines = connection.execute(
                text(
                    "SELECT DISTINCT ENGINE FROM information_schema.tables "
                    "WHERE table_schema = DATABASE() AND ENGINE IS NOT NULL"
                )
            ).scalars().all()
    except SQLAlchemyError as error:
        print(
            "MySQL connectivity check failed "
            f"({type(error).__name__}). Verify the local .env settings and "
            "dedicated database permissions; connection details are omitted."
        )
        return 1

    print(f"MySQL server version: {version}")
    print(f"Database: {database}")
    print(f"Database character set: {charset} ({collation})")
    print(f"Table storage engines: {', '.join(engines) if engines else 'no tables yet'}")
    if authenticated_account.split("@", 1)[0].lower() == "root":
        print("WARNING: Connected as MySQL root; configure a dedicated application user.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
