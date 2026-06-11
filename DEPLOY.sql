CREATE TABLE IF NOT EXISTS presencas (
  id VARCHAR(36) PRIMARY KEY,
  aluno_id VARCHAR(36) NOT NULL,
  data DATE NOT NULL,
  tipo VARCHAR(20) NOT NULL CHECK (tipo IN ('ida_volta', 'so_ida', 'nao_vou')),
  codigo VARCHAR(8) NOT NULL,
  criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(aluno_id, data)
);