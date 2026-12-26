"""Function tools available to the HR/IT Helpdesk Agent."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Literal

import httpx
import psycopg
from agents import RunContextWrapper, function_tool

from src.config import get_settings
from src.rag.retriever import format_search_results, search_policies

logger = logging.getLogger(__name__)


@dataclass
class HelpdeskContext:
    """Per-request mutable context capturing retrieved citations and side effects."""

    channel: str = "text"
    sources: list[str] = field(default_factory=list)
    ticket_id: str | None = None

    def add_source(self, citation: str) -> None:
        if citation not in self.sources:
            self.sources.append(citation)


@function_tool
def search_hr_it_policies(ctx: RunContextWrapper[HelpdeskContext], query: str) -> str:
    """Search HR and IT policy documents using semantic vector search.

    Use this tool for any question about company policies, leave entitlements,
    carryover, sick leave certificates, remote work, home-office stipend, VPN/MFA,
    lost laptops, hardware refresh eligibility, software licenses, or expenses.
    """
    results = search_policies(query)
    for item in results:
        ctx.context.add_source(item["citation"])
    return format_search_results(results)


def _sync_ticket_to_monday(
    ticket_id: str,
    employee_id: str,
    category: str,
    subject: str,
    priority: str,
) -> str | None:
    """Optionally create a mirrored item on monday.com via GraphQL.

    Returns the monday.com item ID on success, or None if unconfigured / failed.
    """
    settings = get_settings()
    api_key = (settings.monday_api_key or "").strip()
    board_id = (settings.monday_board_id or "").strip()
    if not api_key or not board_id:
        return None

    item_name = f"[{ticket_id}] [{category}/{priority.upper()}] {employee_id}: {subject}"
    query = """
    mutation ($board_id: ID!, $item_name: String!) {
      create_item(board_id: $board_id, item_name: $item_name) {
        id
      }
    }
    """
    try:
        with httpx.Client(timeout=15.0) as client:
            response = client.post(
                "https://api.monday.com/v2",
                headers={
                    "Authorization": api_key,
                    "Content-Type": "application/json",
                },
                json={
                    "query": query,
                    "variables": {"board_id": board_id, "item_name": item_name},
                },
            )
            if response.status_code >= 400:
                logger.warning(
                    "monday.com HTTP %d while syncing %s: %s",
                    response.status_code,
                    ticket_id,
                    response.text[:250],
                )
                return None
            payload = response.json()
            if payload.get("errors"):
                logger.warning("monday.com GraphQL error while syncing %s: %s", ticket_id, payload["errors"])
                return None
            item_id = (payload.get("data") or {}).get("create_item", {}).get("id")
            return str(item_id) if item_id else None
    except Exception as exc:
        logger.warning("monday.com sync failed for %s: %s", ticket_id, exc)
        return None


@function_tool
def create_support_ticket(
    ctx: RunContextWrapper[HelpdeskContext],
    employee_id: str,
    category: Literal["HR", "IT"],
    subject: str,
    description: str,
    priority: Literal["low", "medium", "high"] = "medium",
) -> str:
    """Create a real HR or IT support ticket in PostgreSQL (and sync to monday.com if configured).

    Use this tool whenever an employee asks to raise, create, open, or submit a ticket.
    """
    settings = get_settings()
    emp_id = employee_id.strip().upper()
    clean_subject = subject.strip()[:200]
    clean_description = description.strip()

    try:
        with psycopg.connect(settings.database_url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT employee_id FROM employees WHERE employee_id = %s",
                    (emp_id,),
                )
                if cur.fetchone() is None:
                    return f"Failed to create ticket: employee ID '{emp_id}' does not exist."

                cur.execute(
                    """
                    INSERT INTO tickets (employee_id, category, subject, description, priority, status)
                    VALUES (%s, %s, %s, %s, %s, 'open')
                    RETURNING ticket_id
                    """,
                    (emp_id, category, clean_subject, clean_description, priority),
                )
                row = cur.fetchone()
                ticket_id = str(row[0])
            conn.commit()
    except Exception as exc:
        logger.error("Failed to insert ticket for %s: %s", emp_id, exc)
        return f"Failed to create ticket due to database error: {type(exc).__name__}."

    ctx.context.ticket_id = ticket_id

    monday_item_id = _sync_ticket_to_monday(
        ticket_id=ticket_id,
        employee_id=emp_id,
        category=category,
        subject=clean_subject,
        priority=priority,
    )
    if monday_item_id:
        try:
            with psycopg.connect(settings.database_url) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE tickets SET monday_item_id = %s WHERE ticket_id = %s",
                        (monday_item_id, ticket_id),
                    )
                conn.commit()
        except Exception as exc:
            logger.warning("Failed to save monday_item_id for %s: %s", ticket_id, exc)

        return (
            f"Ticket {ticket_id} created successfully in PostgreSQL "
            f"(employee={emp_id}, category={category}, priority={priority}, status=open) "
            f"and synced to monday.com (item ID: {monday_item_id})."
        )

    return (
        f"Ticket {ticket_id} created successfully in PostgreSQL "
        f"(employee={emp_id}, category={category}, priority={priority}, status=open). "
        "Note: monday.com sync was skipped or unavailable."
    )
