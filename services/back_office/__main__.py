"""Back Office service: answers case briefs with the real agents."""

from services.back_office.work import build_back_office, make_handler
from services.common import serve, url_of
from shared.a2a.messages import BACK, FRONT
from shared.audit import AuditLog
from shared.database import data_dir
from shared.settings import load_settings

if __name__ == "__main__":
    folder = data_dir(load_settings().app_env)
    office = build_back_office(folder, AuditLog(folder / "audit.db", folder / "audit.key"))
    serve(BACK, lambda private_key: make_handler(private_key, url_of(FRONT), office))