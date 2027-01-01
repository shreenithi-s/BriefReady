from sqlalchemy.orm import Session


def begin_read_snapshot(db: Session) -> None:
    connection = db.connection()
    dialect = connection.dialect.name

    if dialect == "sqlite":
        connection.exec_driver_sql("BEGIN")
    elif dialect == "postgresql":
        connection.exec_driver_sql(
            "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
        )
    else:
        raise RuntimeError("Unsupported database dialect")


def begin_write_transaction(db: Session) -> None:
    connection = db.connection()
    dialect = connection.dialect.name

    if dialect == "sqlite":
        connection.exec_driver_sql("BEGIN IMMEDIATE")
    elif dialect == "postgresql":
        connection.exec_driver_sql(
            "SET TRANSACTION ISOLATION LEVEL READ COMMITTED"
        )
    else:
        raise RuntimeError("Unsupported database dialect")

    db.info["project_write_transaction"] = db.get_transaction()
