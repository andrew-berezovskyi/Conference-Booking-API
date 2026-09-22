import logging

from app.config import Settings
from app.database import Database
from app.http_api import make_server
from app.repository import Repository
from app.service import ConferenceService


def build_app(settings: Settings):
    database = Database(settings.db_path)
    database.initialize()
    return ConferenceService(Repository(database))


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = Settings()
    service = build_app(settings)
    server = make_server(settings.host, settings.port, service, settings)
    logging.info("API started at http://%s:%s (Swagger: /docs)", settings.host, settings.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logging.info("Shutting down")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
