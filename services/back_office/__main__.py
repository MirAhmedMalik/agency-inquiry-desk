"""Back Office service."""

from services.back_office.fake_agent import make_handler
from services.common import serve, url_of
from shared.a2a.messages import BACK, FRONT

if __name__ == "__main__":
    serve(BACK, lambda private_key: make_handler(private_key, url_of(FRONT)))
