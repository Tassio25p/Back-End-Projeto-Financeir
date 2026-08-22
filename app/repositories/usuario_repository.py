from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.usuario_model import Usuario


class UsuarioRepository:
    """
    Camada responsável por acessar a tabela de usuários no banco.

    Aqui não colocamos regra de negócio.
    Apenas consultas, criação e atualização no banco.
    """

    @staticmethod
    def buscar_por_email(db: Session, email: str):
        """
        Busca um usuário pelo e-mail com comparação estrita e case-insensitive.
        """
        if not email:
            return None
        email_clean = email.strip().lower()
        return db.query(Usuario).filter(func.lower(Usuario.email) == email_clean).first()

    @staticmethod
    def buscar_por_id(db: Session, usuario_id: int):
        """
        Busca um usuário pelo ID.
        """
        return db.query(Usuario).filter(Usuario.id == usuario_id).first()

    @staticmethod
    def criar(db: Session, usuario: Usuario):
        """
        Salva um novo usuário no banco garantindo e-mail higienizado em caixa baixa.
        """
        if usuario.email:
            usuario.email = usuario.email.strip().lower()
        db.add(usuario)
        db.commit()
        db.refresh(usuario)

        return usuario
    
    @staticmethod
    def atualizar(db: Session, usuario: Usuario, dados: dict):
        """
        Atualiza os campos de um usuário.
        """
        for campo, valor in dados.items():
            if campo == "email" and valor:
                valor = str(valor).strip().lower()
            setattr(usuario, campo, valor)

        db.commit()
        db.refresh(usuario)

        return usuario