from app import app, db, Config

def check_config():
    with app.app_context():
        cfg = Config.query.filter_by(chave='app_download_url').first()
        if cfg:
            print(f"app_download_url: '{cfg.valor}'")
        else:
            print("Chave 'app_download_url' não encontrada no banco de dados.")

if __name__ == "__main__":
    check_config()
