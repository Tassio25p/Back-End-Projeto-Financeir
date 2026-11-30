from datetime import date
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_active_user
from app.core.limiter import limiter
from app.database import get_db
from app.models.usuario_model import Usuario
from app.schemas.importacao_schema import (
    ConfirmarImportacaoRequest,
    RespostaImportacaoConfirmar,
    RespostaImportacaoPreview,
)
from app.schemas.transacao_schema import (
    TransacaoCreate,
    TransacaoUpdate,
    TransacaoResponse
)
from app.services.importacao_service import ImportacaoService
from app.services.transacao_service import TransacaoService


router = APIRouter(
    prefix="/transacoes",
    tags=["Transações"]
)


@router.post("/", response_model=TransacaoResponse)
@router.post("", response_model=TransacaoResponse, include_in_schema=False)
def criar_transacao(
    dados: TransacaoCreate,
    db: Session = Depends(get_db),
    usuario_logado: Usuario = Depends(get_current_active_user)
):
    """
    Cria uma nova transação para o usuário logado.

    A transação precisa estar vinculada a uma categoria do próprio usuário.
    """
    return TransacaoService.criar(db, dados, usuario_logado)


@router.get("/", response_model=List[TransacaoResponse])
@router.get("", response_model=List[TransacaoResponse], include_in_schema=False)
def listar_transacoes(
    data_inicio: Optional[date] = Query(None, description="Data inicial do filtro"),
    data_fim: Optional[date] = Query(None, description="Data final do filtro"),
    categoria_id: Optional[int] = Query(None, description="Filtrar por ID da categoria"),
    tipo: Optional[str] = Query(None, description="Filtrar por 'receita' ou 'despesa'"),
    status: Optional[str] = Query(None, description="Filtrar por 'pago' ou 'pendente'"),
    skip: int = Query(0, ge=0, description="Registros para ignorar"),
    limit: int = Query(100, ge=1, le=1000, description="Limite máximo de registros"),
    db: Session = Depends(get_db),
    usuario_logado: Usuario = Depends(get_current_active_user)
):
    """
    Lista transações do usuário logado com filtros e paginação.
    """
    return TransacaoService.listar(
        db=db,
        usuario_logado=usuario_logado,
        data_inicio=data_inicio,
        data_fim=data_fim,
        categoria_id=categoria_id,
        tipo=tipo,
        status=status,
        skip=skip,
        limit=limit
    )


@router.post("/importar/preview", response_model=RespostaImportacaoPreview)
@limiter.limit("10/minute")
async def preview_importacao_extrato(
    request: Request,
    arquivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    usuario_logado: Usuario = Depends(get_current_active_user)
):
    """
    Recebe um extrato CSV ou OFX, extrai os lançamentos, sugere categorias
    e identifica possíveis duplicatas sem gravar no banco.
    """
    return await ImportacaoService.gerar_preview(db, arquivo, usuario_logado)


@router.post(
    "/importar/confirmar",
    response_model=RespostaImportacaoConfirmar,
    status_code=status.HTTP_201_CREATED
)
def confirmar_importacao_extrato(
    dados: ConfirmarImportacaoRequest,
    db: Session = Depends(get_db),
    usuario_logado: Usuario = Depends(get_current_active_user)
):
    """
    Grava em lote as transações revisadas pelo usuário a partir da pré-visualização.
    """
    return ImportacaoService.confirmar_importacao(db, dados, usuario_logado)


@router.patch("/{transacao_id}/toggle-status", response_model=TransacaoResponse)
def alternar_status_transacao(
    transacao_id: int,
    db: Session = Depends(get_db),
    usuario_logado: Usuario = Depends(get_current_active_user)
):
    """
    Alterna rapidamente o status de uma transação entre 'pago' e 'pendente'.
    """
    return TransacaoService.toggle_status(db, transacao_id, usuario_logado)


@router.get("/{transacao_id}", response_model=TransacaoResponse)
def buscar_transacao(
    transacao_id: int,
    db: Session = Depends(get_db),
    usuario_logado: Usuario = Depends(get_current_active_user)
):
    """
    Busca uma transação específica pelo ID.

    Só retorna se a transação pertencer ao usuário logado.
    """
    return TransacaoService.buscar_por_id(db, transacao_id, usuario_logado)


@router.put("/{transacao_id}", response_model=TransacaoResponse)
def atualizar_transacao(
    transacao_id: int,
    dados: TransacaoUpdate,
    escopo: Literal["apenas_esta", "esta_e_proximas", "todas"] = Query(
        "apenas_esta",
        description="Escopo de atualização para transações recorrentes ou parceladas"
    ),
    db: Session = Depends(get_db),
    usuario_logado: Usuario = Depends(get_current_active_user)
):
    """
    Atualiza uma transação existente ou todo o grupo conforme o escopo.
    """
    return TransacaoService.atualizar(
        db,
        transacao_id,
        dados,
        usuario_logado,
        escopo=escopo
    )


@router.delete("/{transacao_id}")
def excluir_transacao(
    transacao_id: int,
    escopo: Literal["apenas_esta", "esta_e_proximas", "todas"] = Query(
        "apenas_esta",
        description="Escopo de exclusão para transações recorrentes ou parceladas"
    ),
    db: Session = Depends(get_db),
    usuario_logado: Usuario = Depends(get_current_active_user)
):
    """
    Exclui uma transação existente ou ocorrências em lote conforme o escopo.
    """
    return TransacaoService.excluir(
        db,
        transacao_id,
        usuario_logado,
        escopo=escopo
    )