
from app.db.base import Base
from app.models import *

from sqlalchemy import (
    CheckConstraint,
    UniqueConstraint,
    ForeignKeyConstraint,
)

for table_name, table in Base.metadata.tables.items():
    print(f"\n{'=' * 60}")
    print(f"TABLE: {table_name}")
    print("=" * 60)

    print("\nCOLUMNS:")
    for column in table.columns:
        print(
            f"  {column.name}: {column.type} "
            f"| nullable={column.nullable} "
            f"| primary_key={column.primary_key}"
        )

    print("\nFOREIGN KEYS:")
    for constraint in table.constraints:
        if isinstance(constraint, ForeignKeyConstraint):
            print(f"  {constraint}")

    print("\nUNIQUE CONSTRAINTS:")
    for constraint in table.constraints:
        if isinstance(constraint, UniqueConstraint):
            print(f"  {constraint}")

    print("\nCHECK CONSTRAINTS:")
    for constraint in table.constraints:
        if isinstance(constraint, CheckConstraint):
            print(f"  {constraint}")
