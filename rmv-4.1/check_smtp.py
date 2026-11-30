from app import app, db, Config

def check_smtp_config():
    with app.app_context():
        chaves = ['smtp_host', 'smtp_port', 'smtp_user', 'smtp_tls']
        print("Configurações SMTP no banco de dados:")
        for chave in chaves:
            cfg = Config.query.filter_by(chave=chave).first()
            if cfg:
                print(f"{chave}: '{cfg.valor}'")
            else:
                print(f"{chave}: Não encontrada")

if __name__ == "__main__":
    check_smtp_config()
