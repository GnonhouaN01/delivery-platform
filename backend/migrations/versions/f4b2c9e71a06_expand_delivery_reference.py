"""Allow delivery references to grow beyond six digits.

Revision ID: f4b2c9e71a06
Revises: e2c7a4b1d609
"""

from alembic import op


revision = "f4b2c9e71a06"
down_revision = "e2c7a4b1d609"
branch_labels = None
depends_on = None

OLD_EXPRESSION = "'LIV-' || lpad(id::text, 6, '0')"
NEW_EXPRESSION = "'LIV-' || lpad(id::text, greatest(6, length(id::text)), '0')"


def _replace_reference(expression: str) -> None:
    op.execute("LOCK TABLE public.deliveries IN ACCESS EXCLUSIVE MODE")
    op.execute(f"""
        DO $$
        DECLARE
            delivery_table constant regclass := 'public.deliveries'::regclass;
            reference_column smallint;
            reference_default oid;
            reference_constraint oid;
            reference_index oid;
        BEGIN
            SELECT a.attnum, d.oid INTO reference_column, reference_default
            FROM pg_catalog.pg_attribute AS a
            JOIN pg_catalog.pg_attrdef AS d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
            WHERE a.attrelid = delivery_table AND a.attname = 'reference'
              AND a.attgenerated = 's' AND a.attnotnull AND NOT a.attisdropped
              AND pg_catalog.format_type(a.atttypid, a.atttypmod) = 'character varying(20)'
              AND a.attacl IS NULL AND a.attoptions IS NULL
              AND a.attcollation = 'pg_catalog."default"'::regcollation
              AND pg_catalog.col_description(delivery_table, a.attnum) IS NULL;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Unexpected delivery reference column definition or metadata';
            END IF;

            SELECT c.oid, c.conindid INTO reference_constraint, reference_index
            FROM pg_catalog.pg_constraint AS c
            JOIN pg_catalog.pg_index AS i ON i.indexrelid = c.conindid
            WHERE c.conrelid = delivery_table AND c.conname = 'deliveries_reference_key'
              AND c.contype = 'u' AND c.conkey = ARRAY[reference_column]
              AND pg_catalog.pg_get_constraintdef(c.oid) = 'UNIQUE (reference)'
              AND i.indisvalid
              AND pg_catalog.obj_description(c.oid, 'pg_constraint') IS NULL
              AND pg_catalog.obj_description(c.conindid, 'pg_class') IS NULL;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Unexpected delivery reference uniqueness constraint';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM pg_catalog.pg_depend AS d
                WHERE (
                    (d.refclassid = 'pg_catalog.pg_class'::regclass
                        AND d.refobjid = delivery_table AND d.refobjsubid = reference_column)
                    OR (d.refclassid = 'pg_catalog.pg_class'::regclass AND d.refobjid = reference_index)
                    OR (d.refclassid = 'pg_catalog.pg_constraint'::regclass
                        AND d.refobjid = reference_constraint)
                )
                AND NOT (
                    (d.classid = 'pg_catalog.pg_attrdef'::regclass AND d.objid = reference_default)
                    OR (d.classid = 'pg_catalog.pg_constraint'::regclass AND d.objid = reference_constraint)
                    OR (d.classid = 'pg_catalog.pg_class'::regclass AND d.objid = reference_index)
                )
            ) THEN
                RAISE EXCEPTION 'Unexpected dependency on delivery reference';
            END IF;

            IF EXISTS (SELECT 1 FROM public.deliveries WHERE reference IS DISTINCT FROM ({expression})) THEN
                RAISE EXCEPTION 'Migration would change an existing delivery reference';
            END IF;
        END;
        $$;
    """)
    op.execute(f"""
        ALTER TABLE public.deliveries ADD COLUMN reference_uc06 varchar(20)
        GENERATED ALWAYS AS ({expression}) STORED NOT NULL
    """)
    op.execute("ALTER TABLE public.deliveries DROP COLUMN reference RESTRICT")
    op.execute("ALTER TABLE public.deliveries RENAME COLUMN reference_uc06 TO reference")
    op.execute("ALTER TABLE public.deliveries ADD CONSTRAINT deliveries_reference_key UNIQUE (reference)")


def upgrade() -> None:
    _replace_reference(NEW_EXPRESSION)


def downgrade() -> None:
    _replace_reference(OLD_EXPRESSION)
