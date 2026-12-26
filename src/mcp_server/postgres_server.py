"""Read-only FastMCP stdio server exposing strictly parameterized PostgreSQL tools.

NEVER expose raw SQL execution to the LLM.
"""

from __future__ import annotations

import logging
import os
import sys
from typing import Any

import psycopg
from fastmcp import FastMCP
from psycopg.rows import dict_row

# Route all logs to stderr so stdout remains clean JSON-RPC for stdio MCP transport.
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("helpdesk.mcp.postgres")

mcp = FastMCP("hr-it-helpdesk-postgres")


def _get_database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        from src.config import get_settings

        url = get_settings().database_url
    return url


def _normalize_employee_id(employee_id: str) -> str:
    return employee_id.strip().upper()


def _serialize_row(row: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in row.items():
        if hasattr(value, "isoformat"):
            out[key] = value.isoformat()
        else:
            out[key] = value
    return out


@mcp.tool()
def get_employee_profile(employee_id: str) -> dict[str, Any]:
    """Fetch an employee's profile record (role, department, manager, location, contact details).

    Parameters are strictly bound in a read-only SELECT query.
    """
    emp_id = _normalize_employee_id(employee_id)
    logger.info("get_employee_profile(employee_id=%s)", emp_id)
    with psycopg.connect(_get_database_url(), row_factory=dict_row) as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    employee_id,
                    full_name,
                    department,
                    role,
                    manager_id,
                    manager_name,
                    location,
                    joined_date,
                    email,
                    phone,
                    gov_id
                FROM employees
                WHERE employee_id = %s
                """,
                (emp_id,),
            )
            row = cur.fetchone()
    if not row:
        return {"found": False, "employee_id": emp_id, "message": f"No employee found with ID {emp_id}."}
    return {"found": True, **_serialize_row(row)}


@mcp.tool()
def get_leave_balance(employee_id: str) -> dict[str, Any]:
    """Fetch total, used, and remaining annual, sick, and casual leave days for an employee."""
    emp_id = _normalize_employee_id(employee_id)
    logger.info("get_leave_balance(employee_id=%s)", emp_id)
    with psycopg.connect(_get_database_url(), row_factory=dict_row) as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    e.employee_id,
                    e.full_name,
                    l.annual_total,
                    l.annual_used,
                    (l.annual_total - l.annual_used) AS annual_remaining,
                    l.sick_total,
                    l.sick_used,
                    (l.sick_total - l.sick_used) AS sick_remaining,
                    l.casual_total,
                    l.casual_used,
                    (l.casual_total - l.casual_used) AS casual_remaining,
                    l.updated_at
                FROM employees e
                JOIN leave_balances l ON l.employee_id = e.employee_id
                WHERE e.employee_id = %s
                """,
                (emp_id,),
            )
            row = cur.fetchone()
    if not row:
        return {"found": False, "employee_id": emp_id, "message": f"No leave balance found for {emp_id}."}
    return {"found": True, **_serialize_row(row)}


@mcp.tool()
def get_it_assets(employee_id: str) -> dict[str, Any]:
    """Fetch assigned IT hardware assets, serial numbers, warranty expiry, and status for an employee."""
    emp_id = _normalize_employee_id(employee_id)
    logger.info("get_it_assets(employee_id=%s)", emp_id)
    with psycopg.connect(_get_database_url(), row_factory=dict_row) as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    asset_id,
                    employee_id,
                    device_type,
                    model,
                    serial_number,
                    assigned_date,
                    warranty_expiry,
                    status
                FROM it_assets
                WHERE employee_id = %s
                ORDER BY asset_id
                """,
                (emp_id,),
            )
            rows = cur.fetchall()
    return {
        "employee_id": emp_id,
        "count": len(rows),
        "assets": [_serialize_row(r) for r in rows],
    }


@mcp.tool()
def get_employee_tickets(employee_id: str) -> dict[str, Any]:
    """Fetch open and historical HR/IT support tickets for an employee."""
    emp_id = _normalize_employee_id(employee_id)
    logger.info("get_employee_tickets(employee_id=%s)", emp_id)
    with psycopg.connect(_get_database_url(), row_factory=dict_row) as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    ticket_id,
                    employee_id,
                    category,
                    subject,
                    description,
                    priority,
                    status,
                    monday_item_id,
                    created_at
                FROM tickets
                WHERE employee_id = %s
                ORDER BY created_at DESC, id DESC
                """,
                (emp_id,),
            )
            rows = cur.fetchall()
    return {
        "employee_id": emp_id,
        "count": len(rows),
        "tickets": [_serialize_row(r) for r in rows],
    }


if __name__ == "__main__":
    mcp.run(transport="stdio", show_banner=False)
