"""
API de Confirmação de Presença - PI TransporteAPP
Projeto em grupo — módulo backend por: Leonardo Lima
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
from datetime import date, datetime, timezone
import uuid
import hashlib
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text


load_dotenv()

DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL and DATABASE_URL.startswith("mysql://"):
    DATABASE_URL = DATABASE_URL.replace("mysql://", "mysql+pymysql://", 1)

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL não configurada no .env ou nas variáveis do Railway!")

engine = create_engine(DATABASE_URL)

app = FastAPI(
    title="TransporteAPP — Confirmação de Presença",
    description="API backend do módulo de presença do PI TransporteAPP",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


TIPOS_VALIDOS = {"ida_volta", "so_ida", "nao_vou"}

class ConfirmarPresencaRequest(BaseModel):
    aluno_id: str
    tipo: str
    data: Optional[date] = None


class PresencaResponse(BaseModel):
    id: str
    aluno_id: str
    data: str
    tipo: str
    codigo: str
    criado_em: str
    atualizado: bool


def gerar_codigo(aluno_id: str, data_presenca: date) -> str:
    base = f"{aluno_id}-{data_presenca.isoformat()}"
    return hashlib.sha256(base.encode()).hexdigest()[:8].upper()


def hoje_utc() -> date:
    return datetime.now(timezone.utc).date()



@app.get("/")
def raiz():
    return {"status": "online", "servico": "TransporteAPP — Presença API (MySQL)"}


@app.get("/health")
def health():
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}


@app.post("/presenca", response_model=PresencaResponse)
def confirmar_presenca(body: ConfirmarPresencaRequest):
    if body.tipo not in TIPOS_VALIDOS:
        raise HTTPException(
            status_code=400,
            detail=f"Tipo inválido: '{body.tipo}'. Use: {sorted(TIPOS_VALIDOS)}"
        )

    data_presenca = body.data or hoje_utc()
    codigo = gerar_codigo(body.aluno_id, data_presenca)
    agora = datetime.now(timezone.utc)

    try:
        with engine.connect() as conn:
            # Verifica se já existe presença do aluno no dia
            query_busca = text("SELECT id FROM presencas WHERE aluno_id = :aluno_id AND data = :data")
            existente = conn.execute(query_busca, {"aluno_id": body.aluno_id, "data": data_presenca}).fetchone()

            if existente:
                # Atualiza registro existente
                registro_id = existente[0]
                query_update = text("""
                    UPDATE presencas 
                    SET tipo = :tipo, codigo = :codigo 
                    WHERE id = :id
                """)
                conn.execute(query_update, {"tipo": body.tipo, "codigo": codigo, "id": registro_id})
                conn.commit()
                atualizado = True
                id_final = registro_id
            else:
                # Cria novo registro
                novo_id = str(uuid.uuid4())
                query_insert = text("""
                    INSERT INTO presencas (id, aluno_id, data, tipo, codigo, criado_em)
                    VALUES (:id, :aluno_id, :data, :tipo, :codigo, :criado_em)
                """)
                conn.execute(query_insert, {
                    "id": novo_id, "aluno_id": body.aluno_id, "data": data_presenca, 
                    "tipo": body.tipo, "codigo": codigo, "criado_em": agora
                })
                conn.commit()
                atualizado = False
                id_final = novo_id

            return PresencaResponse(
                id=id_final, aluno_id=body.aluno_id, data=data_presenca.isoformat(), 
                tipo=body.tipo, codigo=codigo, criado_em=agora.isoformat(), atualizado=atualizado
            )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao salvar presença no MySQL: {str(e)}")


@app.get("/presenca/{aluno_id}")
def buscar_presenca_hoje(aluno_id: str):
    try:
        with engine.connect() as conn:
            query = text("SELECT * FROM presencas WHERE aluno_id = :aluno_id AND data = :data")
            resultado = conn.execute(query, {"aluno_id": aluno_id, "data": hoje_utc()}).mappings().fetchone()
            
            if resultado:
                # Converte tipos para o formato esperado pelo JSON
                res_dict = dict(resultado)
                res_dict["data"] = str(res_dict["data"])
                res_dict["criado_em"] = str(res_dict["criado_em"])
                return res_dict
            return None
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/presenca/{aluno_id}/codigo")
def buscar_codigo(aluno_id: str):
    try:
        with engine.connect() as conn:
            query = text("SELECT codigo, tipo FROM presencas WHERE aluno_id = :aluno_id AND data = :data")
            resultado = conn.execute(query, {"aluno_id": aluno_id, "data": hoje_utc()}).mappings().fetchone()
            
            if not resultado:
                raise HTTPException(status_code=404, detail="Aluno ainda não confirmou presença hoje.")
            
            return {"codigo": resultado["codigo"], "tipo": resultado["tipo"]}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/presencas/dia")
def listar_presencas_do_dia(data: Optional[date] = None):
    data_consulta = data or hoje_utc()
    try:
        with engine.connect() as conn:
            query = text("SELECT aluno_id, tipo, codigo FROM presencas WHERE data = :data")
            resultados = conn.execute(query, {"data": data_consulta}).mappings().fetchall()
            
            lista_presencas = [dict(r) for r in resultados]
            
            return {
                "data": data_consulta.isoformat(),
                "total": len(lista_presencas),
                "presencas": lista_presencas,
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/presenca/{aluno_id}")
def cancelar_presenca(aluno_id: str):
    try:
        with engine.connect() as conn:
            query_delete = text("DELETE FROM presencas WHERE aluno_id = :aluno_id AND data = :data")
            resultado = conn.execute(query_delete, {"aluno_id": aluno_id, "data": hoje_utc()})
            conn.commit()
            
            if resultado.rowcount == 0:
                raise HTTPException(status_code=404, detail="Nenhum registro encontrado para hoje.")
            return {"mensagem": "Presença cancelada com sucesso."}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))