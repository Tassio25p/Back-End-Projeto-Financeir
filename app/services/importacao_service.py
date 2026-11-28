import csv
import io
import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Optional

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.models.categoria_model import Categoria
from app.models.transacao_model import Transacao
from app.models.usuario_model import Usuario
from app.repositories.categoria_repository import CategoriaRepository
from app.services.gamificacao_service import GamificacaoService, XP_IMPORTACAO_EXTRATO
from app.schemas.importacao_schema import (
    ConfirmarImportacaoRequest,
    ItemImportacaoPreview,
    RespostaImportacaoPreview,
)

TAMANHO_MAXIMO_BYTES = 2 * 1024 * 1024  # 2 MB
EXTENSOES_PERMITIDAS = (".csv", ".ofx")

COLUNAS_DATA = {
    "data",
    "date",
    "dt",
    "data lancamento",
    "data da operacao",
    "data operacao",
    "data transacao",
    "data movimento",
}
COLUNAS_DESCRICAO = {
    "descricao",
    "title",
    "historico",
    "estabelecimento",
    "lancamento",
    "memo",
    "nome",
    "detalhes",
}
COLUNAS_VALOR = {
    "valor",
    "amount",
    "valor (r$)",
    "valor r$",
    "quantia",
    "value",
}
COLUNAS_METODO = {
    "metodo",
    "metodo_pagamento",
    "metodo pagamento",
    "forma pagamento",
    "pagamento",
    "meio",
}

PALAVRAS_CHAVE_CATEGORIAS = {
    "alimentacao": [
        "ifood", "uber eats", "rappi", "restaurante", "lanchonete", "padaria",
        "mercado", "supermercado", "hortifruti", "acougue", "cafe", "burger",
        "pizza", "alimentacao", "comida", "atacadao", "assai", "carrefour",
    ],
    "transporte": [
        "uber", "99app", "99pop", "cabify", "posto", "combustivel", "gasolina",
        "etanol", "estacionamento", "pedagio", "metro", "onibus", "passagem",
        "transporte", "sem parar", "veloe",
    ],
    "moradia": [
        "aluguel", "condominio", "iptu", "energia", "enel", "cemig", "copel",
        "light", "agua", "sabesp", "sanepar", "gas", "internet", "claro",
        "vivo", "tim", "moradia",
    ],
    "lazer": [
        "cinema", "ingresso", "show", "teatro", "viagem", "hotel", "airbnb",
        "bar", "steam", "playstation", "xbox", "lazer",
    ],
    "saude": [
        "farmacia", "drogaria", "droga", "raia", "pacheco", "hospital",
        "clinica", "medico", "dentista", "exame", "consulta", "plano de saude",
        "unimed", "saude",
    ],
    "assinaturas": [
        "netflix", "spotify", "amazon prime", "prime video", "disney", "hbo",
        "max", "youtube", "apple", "icloud", "chatgpt", "openai", "assinatura",
        "mensalidade",
    ],
    "salario": [
        "salario", "folha", "pro-labore", "prolabore", "remuneracao",
        "holerite", "decimo terceiro", "13o", "vencimento salario",
    ],
}


def _normalizar_texto(texto: str) -> str:
    """Remove acentos e normaliza espaços/caixa para comparação robusta."""
    sem_acentos = "".join(
        caractere
        for caractere in unicodedata.normalize("NFKD", texto or "")
        if not unicodedata.combining(caractere)
    )
    return re.sub(r"\s+", " ", sem_acentos).strip().lower()


def _decodificar_conteudo(conteudo_bytes: bytes) -> str:
    """Decodifica bytes em UTF-8 (com BOM) ou Latin-1 (padrão comum de bancos brasileiros)."""
    try:
        return conteudo_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        return conteudo_bytes.decode("latin-1")


def _parsear_data(valor_bruto: str) -> date:
    """Converte datas brasileiras, ISO ou OFX para datetime.date."""
    texto = (valor_bruto or "").strip()
    if not texto:
        raise ValueError("Data vazia.")

    # Remove horário em strings ISO/CSV como "2026-11-15 10:30:00"
    texto_data = texto.split(" ")[0].split("T")[0]

    for formato in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%Y/%m/%d", "%d/%m/%y"):
        try:
            return datetime.strptime(texto_data, formato).date()
        except ValueError:
            continue

    # Formato OFX DTPOSTED (ex.: 20261115120000[-3:BRT])
    match_ofx = re.match(r"^(\d{8})", texto)
    if match_ofx:
        return datetime.strptime(match_ofx.group(1), "%Y%m%d").date()

    raise ValueError(f"Formato de data não reconhecido: '{valor_bruto}'.")


def _parsear_valor(valor_bruto: str) -> Decimal:
    """Converte valores numéricos (BR '-1.234,56' ou US '1234.56') em Decimal."""
    texto = (valor_bruto or "").strip()
    if not texto:
        raise ValueError("Valor vazio.")

    negativo_parenteses = texto.startswith("(") and texto.endswith(")")
    if negativo_parenteses:
        texto = texto[1:-1].strip()

    limpo = re.sub(r"[R$\s\u00a0]", "", texto)
    if not limpo:
        raise ValueError("Valor vazio.")

    if "," in limpo and "." in limpo:
        if limpo.rfind(",") > limpo.rfind("."):
            limpo = limpo.replace(".", "").replace(",", ".")
        else:
            limpo = limpo.replace(",", "")
    elif "," in limpo:
        limpo = limpo.replace(",", ".")

    try:
        valor = Decimal(limpo).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except InvalidOperation as erro:
        raise ValueError(f"Valor inválido: '{valor_bruto}'.") from erro

    if negativo_parenteses and valor > 0:
        valor = -valor

    return valor


def _inferir_metodo_pagamento(descricao: str, metodo_informado: Optional[str] = None) -> str:
    """Infere o método de pagamento a partir da coluna ou descrição, com padrão 'Outro'."""
    if metodo_informado and metodo_informado.strip():
        return metodo_informado.strip()[:50]

    desc_norm = _normalizar_texto(descricao)
    if "pix" in desc_norm:
        return "Pix"
    if "boleto" in desc_norm:
        return "Boleto"
    if any(palavra in desc_norm for palavra in ("cartao", "credito", "debito", "master", "visa")):
        return "Cartão"
    if any(palavra in desc_norm for palavra in ("ted", "doc", "transferencia")):
        return "Transferência"
    return "Outro"


def _construir_item_normalizado(
    descricao: str,
    valor: Decimal,
    data_lancamento: date,
    metodo_informado: Optional[str] = None,
) -> dict:
    """Normaliza sinal do valor para tipo ('receita'/'despesa') e valor absoluto."""
    if valor == Decimal("0.00"):
        raise ValueError("Lançamento com valor zero ignorado.")

    tipo = "despesa" if valor < 0 else "receita"
    descricao_limpa = re.sub(r"\s+", " ", (descricao or "")).strip()[:150]
    if not descricao_limpa:
        raise ValueError("Descrição vazia.")

    return {
        "descricao": descricao_limpa,
        "valor": abs(valor),
        "tipo": tipo,
        "data": data_lancamento,
        "metodo_pagamento": _inferir_metodo_pagamento(descricao_limpa, metodo_informado),
    }


class ImportacaoService:
    """Serviço responsável pelo parsing de extratos CSV/OFX, sugestão de categorias e gravação em lote."""

    @staticmethod
    def _detectar_delimitador_csv(texto: str) -> str:
        """Identifica delimitador ';' ou ',' a partir das primeiras linhas não vazias."""
        linhas = [linha for linha in texto.splitlines() if linha.strip()][:5]
        amostra = "\n".join(linhas)
        cabecalho = linhas[0] if linhas else ""

        if cabecalho.count(";") > cabecalho.count(","):
            return ";"
        if cabecalho.count(",") > cabecalho.count(";"):
            return ","

        try:
            dialeto = csv.Sniffer().sniff(amostra, delimiters=";,")
            return dialeto.delimiter
        except csv.Error:
            return ";" if ";" in cabecalho else ","

    @staticmethod
    def _mapear_colunas_csv(cabecalhos: list[str]) -> dict[str, str]:
        """Mapeia nomes reais das colunas do CSV para os campos esperados."""
        mapeamento: dict[str, str] = {}
        for coluna_original in cabecalhos:
            coluna_norm = _normalizar_texto(coluna_original)
            if coluna_norm in COLUNAS_DATA and "data" not in mapeamento:
                mapeamento["data"] = coluna_original
            elif coluna_norm in COLUNAS_DESCRICAO and "descricao" not in mapeamento:
                mapeamento["descricao"] = coluna_original
            elif coluna_norm in COLUNAS_VALOR and "valor" not in mapeamento:
                mapeamento["valor"] = coluna_original
            elif coluna_norm in COLUNAS_METODO and "metodo" not in mapeamento:
                mapeamento["metodo"] = coluna_original
        return mapeamento

    @staticmethod
    def parsear_csv(texto: str) -> tuple[list[dict], list[str]]:
        """Faz parsing de extrato bancário em formato CSV usando apenas a biblioteca padrão."""
        delimitador = ImportacaoService._detectar_delimitador_csv(texto)
        leitor = csv.DictReader(io.StringIO(texto), delimiter=delimitador)

        if not leitor.fieldnames:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Arquivo CSV sem cabeçalho válido."
            )

        colunas = ImportacaoService._mapear_colunas_csv(leitor.fieldnames)
        if not {"data", "descricao", "valor"}.issubset(colunas.keys()):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Colunas obrigatórias não encontradas no CSV (esperado: data, descrição e valor)."
            )

        itens: list[dict] = []
        erros: list[str] = []

        for numero_linha, linha in enumerate(leitor, start=2):
            if not any((valor or "").strip() for valor in linha.values() if valor is not None):
                continue

            try:
                data_lancamento = _parsear_data(linha.get(colunas["data"], ""))
                valor = _parsear_valor(linha.get(colunas["valor"], ""))
                descricao = linha.get(colunas["descricao"], "")
                metodo = linha.get(colunas["metodo"], "") if "metodo" in colunas else None

                itens.append(
                    _construir_item_normalizado(
                        descricao=descricao,
                        valor=valor,
                        data_lancamento=data_lancamento,
                        metodo_informado=metodo,
                    )
                )
            except ValueError as erro:
                erros.append(f"Linha {numero_linha}: {erro}")

        return itens, erros

    @staticmethod
    def _extrair_tag_ofx(bloco: str, tag: str) -> str:
        """Extrai o valor de uma tag OFX suportando SGML (sem fechamento) e XML."""
        match = re.search(rf"<{tag}>\s*([^<\r\n]+)", bloco, re.IGNORECASE)
        return match.group(1).strip() if match else ""

    @staticmethod
    def parsear_ofx(texto: str) -> tuple[list[dict], list[str]]:
        """Faz parsing de blocos <STMTTRN> de arquivos OFX sem dependências externas."""
        blocos = re.findall(
            r"<STMTTRN>(.*?)(?:</STMTTRN>|(?=<STMTTRN>)|(?=</BANKTRANLIST>)|$)",
            texto,
            flags=re.IGNORECASE | re.DOTALL,
        )

        if not blocos:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Nenhuma transação (<STMTTRN>) encontrada no arquivo OFX."
            )

        itens: list[dict] = []
        erros: list[str] = []

        for indice, bloco in enumerate(blocos, start=1):
            try:
                dt_posted = ImportacaoService._extrair_tag_ofx(bloco, "DTPOSTED")
                trn_amt = ImportacaoService._extrair_tag_ofx(bloco, "TRNAMT")
                memo = ImportacaoService._extrair_tag_ofx(bloco, "MEMO")
                name = ImportacaoService._extrair_tag_ofx(bloco, "NAME")
                trn_type = ImportacaoService._extrair_tag_ofx(bloco, "TRNTYPE")

                descricao = memo or name or trn_type or "Lançamento OFX"
                data_lancamento = _parsear_data(dt_posted)
                valor = _parsear_valor(trn_amt)

                itens.append(
                    _construir_item_normalizado(
                        descricao=descricao,
                        valor=valor,
                        data_lancamento=data_lancamento,
                    )
                )
            except ValueError as erro:
                erros.append(f"Transação OFX #{indice}: {erro}")

        return itens, erros

    @staticmethod
    def _sugerir_categoria_id(
        descricao: str,
        tipo: str,
        categorias_usuario: list[Categoria],
    ) -> Optional[int]:
        """Sugere categoria do usuário via palavras-chave, com fallback para 'Outros'."""
        desc_norm = _normalizar_texto(descricao)

        # 1. Tenta casar pelo próprio nome das categorias do usuário
        for categoria in categorias_usuario:
            cat_norm = _normalizar_texto(categoria.nome)
            if cat_norm and cat_norm != "outros" and cat_norm in desc_norm and categoria.tipo == tipo:
                return categoria.id

        # 2. Tenta casar pelo dicionário de palavras-chave por grupo semântico
        grupo_identificado = None
        for grupo, palavras in PALAVRAS_CHAVE_CATEGORIAS.items():
            if any(palavra in desc_norm for palavra in palavras):
                grupo_identificado = grupo
                break

        if grupo_identificado:
            for categoria in categorias_usuario:
                cat_norm = _normalizar_texto(categoria.nome)
                if grupo_identificado in cat_norm and categoria.tipo == tipo:
                    return categoria.id
            for categoria in categorias_usuario:
                if grupo_identificado in _normalizar_texto(categoria.nome):
                    return categoria.id

        # 3. Fallback para categoria 'Outros' do usuário
        for categoria in categorias_usuario:
            if _normalizar_texto(categoria.nome) == "outros" and categoria.tipo == tipo:
                return categoria.id
        for categoria in categorias_usuario:
            if _normalizar_texto(categoria.nome) == "outros":
                return categoria.id

        return categorias_usuario[0].id if categorias_usuario else None

    @staticmethod
    def _buscar_chaves_existentes(
        db: Session,
        usuario_id: int,
        itens: list[dict],
    ) -> set[tuple[date, Decimal, str]]:
        """Consulta transações existentes no intervalo de datas para detectar duplicatas."""
        if not itens:
            return set()

        data_min = min(item["data"] for item in itens)
        data_max = max(item["data"] for item in itens)

        existentes = (
            db.query(Transacao.data, Transacao.valor, Transacao.descricao)
            .filter(
                Transacao.usuario_id == usuario_id,
                Transacao.data >= data_min,
                Transacao.data <= data_max,
            )
            .all()
        )

        return {
            (
                registro.data,
                Decimal(registro.valor).quantize(Decimal("0.01")),
                registro.descricao.strip().lower(),
            )
            for registro in existentes
        }

    @staticmethod
    async def gerar_preview(
        db: Session,
        arquivo: UploadFile,
        usuario_logado: Usuario,
    ) -> RespostaImportacaoPreview:
        """Valida o arquivo enviado, faz o parsing e retorna preview com categorias e duplicatas."""
        nome_arquivo = (arquivo.filename or "").lower()
        if not nome_arquivo.endswith(EXTENSOES_PERMITIDAS):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Formato de arquivo inválido. Envie apenas arquivos .csv ou .ofx."
            )

        conteudo_bytes = await arquivo.read(TAMANHO_MAXIMO_BYTES + 1)
        if len(conteudo_bytes) > TAMANHO_MAXIMO_BYTES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="O arquivo excede o limite máximo permitido de 2 MB."
            )

        if not conteudo_bytes.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="O arquivo enviado está vazio."
            )

        texto = _decodificar_conteudo(conteudo_bytes)

        if nome_arquivo.endswith(".csv"):
            itens_brutos, erros = ImportacaoService.parsear_csv(texto)
        else:
            itens_brutos, erros = ImportacaoService.parsear_ofx(texto)

        categorias_usuario = CategoriaRepository.listar_por_usuario(db, usuario_logado.id)
        chaves_existentes = ImportacaoService._buscar_chaves_existentes(
            db,
            usuario_logado.id,
            itens_brutos,
        )

        itens_preview: list[ItemImportacaoPreview] = []
        total_duplicatas = 0

        for item in itens_brutos:
            categoria_id = ImportacaoService._sugerir_categoria_id(
                item["descricao"],
                item["tipo"],
                categorias_usuario,
            )
            chave = (item["data"], item["valor"], item["descricao"].strip().lower())
            eh_duplicata = chave in chaves_existentes
            if eh_duplicata:
                total_duplicatas += 1

            itens_preview.append(
                ItemImportacaoPreview(
                    descricao=item["descricao"],
                    valor=item["valor"],
                    tipo=item["tipo"],
                    data=item["data"],
                    metodo_pagamento=item["metodo_pagamento"],
                    categoria_id=categoria_id,
                    possivel_duplicata=eh_duplicata,
                )
            )

        return RespostaImportacaoPreview(
            itens=itens_preview,
            total_lidos=len(itens_preview),
            total_duplicatas=total_duplicatas,
            erros=erros,
        )

    @staticmethod
    def confirmar_importacao(
        db: Session,
        dados: ConfirmarImportacaoRequest,
        usuario_logado: Usuario,
    ) -> dict[str, int]:
        """Valida posse das categorias e grava todas as transações em um único commit."""
        categoria_ids_solicitados = {item.categoria_id for item in dados.itens}

        categorias_validas = (
            db.query(Categoria.id)
            .filter(
                Categoria.usuario_id == usuario_logado.id,
                Categoria.id.in_(categoria_ids_solicitados),
            )
            .all()
        )
        ids_validos = {registro.id for registro in categorias_validas}
        ids_invalidos = categoria_ids_solicitados - ids_validos

        if ids_invalidos:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uma ou mais categorias informadas são inválidas para este usuário."
            )

        novas_transacoes = [
            Transacao(
                descricao=item.descricao.strip(),
                valor=item.valor,
                tipo=item.tipo,
                data=item.data,
                metodo_pagamento=item.metodo_pagamento or "Outro",
                observacao=item.observacao,
                is_recorrente=False,
                is_fixed=False,
                is_parcelado=False,
                status="pago",
                data_vencimento=item.data,
                usuario_id=usuario_logado.id,
                categoria_id=item.categoria_id,
            )
            for item in dados.itens
        ]

        db.add_all(novas_transacoes)
        db.commit()

        if len(novas_transacoes) > 0:
            hoje = GamificacaoService.hoje_brasil()
            GamificacaoService.tentar_registrar_evento(
                db=db,
                usuario=usuario_logado,
                tipo_evento="importacao_extrato",
                chave_unica=f"importacao:{hoje.isoformat()}",
                xp_ganho=XP_IMPORTACAO_EXTRATO,
                descricao=f"Extrato importado com {len(novas_transacoes)} lançamento(s)",
            )

        return {"importadas": len(novas_transacoes)}
