"""Front Desk service. For now it only receives; its agents come in later steps."""

from services.common import serve
from shared.a2a.messages import FRONT

if __name__ == "__main__":
    serve(FRONT, lambda private_key: None)
