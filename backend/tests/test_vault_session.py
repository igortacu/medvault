"""Requests never carry a user id: the vault comes from the session.

Filtering a category used to send `?patient_id=<uuid>`. The backend now reads whose
vault to use from the session (the caller's own, or the patient chosen with
POST /api/v1/caregivers/vault/switch), so no data route takes a patient or user id.
"""
import unittest
from types import SimpleNamespace
from uuid import UUID

from fastapi.routing import APIRoute

from app.auth.dependencies import vault_patient_id
from app.main import create_app

USER = "11111111-1111-1111-1111-111111111111"
PATIENT = "22222222-2222-2222-2222-222222222222"
# Ids that identify a single thing, not a person, and are fine in a path.
RESOURCE_IDS = {"document_id", "export_id", "link_id", "connection_id", "institution_id"}


class VaultFromSessionTests(unittest.TestCase):
    def test_own_vault_by_default(self):
        ctx = SimpleNamespace(user_id=USER, acting_patient_id=None)
        self.assertEqual(vault_patient_id(ctx), UUID(USER))

    def test_switched_vault_comes_from_the_session(self):
        ctx = SimpleNamespace(user_id=USER, acting_patient_id=PATIENT)
        self.assertEqual(vault_patient_id(ctx), UUID(PATIENT))

    def test_no_route_takes_a_user_or_patient_id(self):
        app = create_app()
        for route in app.routes:
            if not isinstance(route, APIRoute):
                continue
            params = {p.name for p in route.dependant.query_params}
            params |= {p.name for p in route.dependant.path_params}
            params |= {p.name for p in route.dependant.body_params}
            for name in params - RESOURCE_IDS:
                self.assertNotIn("patient_id", name, f"{route.path} takes {name}")
                self.assertNotIn("user_id", name, f"{route.path} takes {name}")

    def test_category_filters_take_no_ids(self):
        app = create_app()
        route = next(
            r for r in app.routes
            if isinstance(r, APIRoute) and r.path == "/api/v1/prescriptions"
        )
        self.assertEqual(
            {p.name for p in route.dependant.query_params},
            {"source", "date", "specialty"},
        )


if __name__ == "__main__":
    unittest.main()
