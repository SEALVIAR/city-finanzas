-- Historia: no hay FK ni disparador que la convierta en contabilidad.
CREATE TABLE lotes_historial (
    id TEXT PRIMARY KEY NOT NULL,
    version TEXT NOT NULL CHECK(version='1.0'),
    fecha_ingestion_utc TEXT NOT NULL,
    manifiesto_json TEXT NOT NULL CHECK(json_valid(manifiesto_json)),
    huella_evidencia TEXT NOT NULL
) STRICT;
CREATE TABLE registros_origen (
    id TEXT PRIMARY KEY NOT NULL, lote_id TEXT REFERENCES lotes_historial(id),
    fuente TEXT NOT NULL CHECK(fuente IN ('EXCEL','MANUAL','TELEGRAM')),
    referencia_origen TEXT NOT NULL,
    huella_archivo TEXT,
    contenido_original TEXT NOT NULL CHECK(json_valid(contenido_original)),
    fecha_ingestion_utc TEXT NOT NULL,
    estado_revision TEXT NOT NULL CHECK(estado_revision IN ('ACEPTADO','PENDIENTE','EXCLUIDO')),
    motivo_revision TEXT NOT NULL,
    CHECK((fuente='EXCEL' AND lote_id IS NOT NULL AND huella_archivo IS NOT NULL AND json_valid(referencia_origen) AND json_type(referencia_origen)='array' AND json_array_length(referencia_origen)=3) OR (fuente<>'EXCEL' AND lote_id IS NULL AND huella_archivo IS NULL)),
    UNIQUE(fuente,huella_archivo,referencia_origen)
) STRICT;
CREATE UNIQUE INDEX origen_no_excel ON registros_origen(fuente,referencia_origen) WHERE fuente<>'EXCEL';
CREATE TABLE historial_analitico (
    id TEXT PRIMARY KEY NOT NULL,
    registro_origen_id TEXT NOT NULL UNIQUE REFERENCES registros_origen(id),
    tipo_confirmado TEXT CHECK(tipo_confirmado IN ('INGRESO','GASTO','CARGO_INTERES_COMISION','AJUSTE','ABONO_PRINCIPAL','COBRO_PRINCIPAL','DEVOLUCION','INTERES_PAGADO','PAGO_TARJETA','PRESTAMO_OTORGADO','PRESTAMO_RECIBIDO','TRANSFERENCIA')),
    importe_centavos INTEGER CHECK(importe_centavos>=0),
    moneda TEXT NOT NULL CHECK(moneda='COP'),
    fecha_observada TEXT, fecha_estimada TEXT, periodo_nominal TEXT,
    descripcion TEXT, categoria_id TEXT REFERENCES categorias(id),
    estado_validacion TEXT NOT NULL CHECK(estado_validacion IN ('ACEPTADO','PENDIENTE','EXCLUIDO')),
    motivo TEXT NOT NULL,
    id_hecho_estable TEXT UNIQUE,
    CHECK((estado_validacion='ACEPTADO' AND id_hecho_estable IS NOT NULL AND tipo_confirmado IS NOT NULL
        AND fecha_observada IS NOT NULL AND fecha_estimada IS NULL AND importe_centavos IS NOT NULL AND importe_centavos>0)
        OR (estado_validacion<>'ACEPTADO' AND id_hecho_estable IS NULL))
) STRICT;
CREATE TABLE uso_analitico (
    registro_origen_id TEXT PRIMARY KEY NOT NULL REFERENCES historial_analitico(registro_origen_id),
    uso_analitico TEXT NOT NULL CHECK(uso_analitico IN ('ANALITICO_BRUTO','SOLO_DESCRIPTIVO','PENDIENTE','EXCLUIDO')),
    afecta_saldo_operativo INTEGER NOT NULL DEFAULT 0 CHECK(afecta_saldo_operativo=0),
    incluye_en_ingreso_gasto_bruto INTEGER NOT NULL CHECK(incluye_en_ingreso_gasto_bruto=(uso_analitico='ANALITICO_BRUTO'))
) STRICT;
CREATE TRIGGER validar_uso BEFORE INSERT ON uso_analitico
WHEN NOT EXISTS (SELECT 1 FROM historial_analitico h JOIN registros_origen r ON r.id=h.registro_origen_id
  WHERE h.registro_origen_id=NEW.registro_origen_id AND h.estado_validacion=r.estado_revision
  AND ((h.estado_validacion='ACEPTADO' AND
    ((NEW.uso_analitico='ANALITICO_BRUTO' AND h.tipo_confirmado IN ('INGRESO','GASTO','CARGO_INTERES_COMISION')) OR
     (NEW.uso_analitico='SOLO_DESCRIPTIVO' AND h.tipo_confirmado NOT IN ('INGRESO','GASTO','CARGO_INTERES_COMISION'))))
    OR (h.estado_validacion IN ('PENDIENTE','EXCLUIDO') AND NEW.uso_analitico=h.estado_validacion)))
BEGIN SELECT RAISE(ABORT,'Politica historica incoherente'); END;
CREATE TABLE evidencia_documental (
    registro_origen_id TEXT PRIMARY KEY NOT NULL REFERENCES historial_analitico(registro_origen_id),
    clase_evidencia TEXT NOT NULL,
    aceptacion_documental TEXT NOT NULL CHECK(aceptacion_documental='ACEPTADA_CON_LIMITACION'),
    clasificacion_mas_cercana TEXT, limitacion TEXT NOT NULL,
    contenido_json TEXT NOT NULL CHECK(json_valid(contenido_json))
) STRICT;
CREATE TRIGGER validar_evidencia BEFORE INSERT ON evidencia_documental
WHEN NOT EXISTS(SELECT 1 FROM historial_analitico WHERE registro_origen_id=NEW.registro_origen_id AND estado_validacion='PENDIENTE')
BEGIN SELECT RAISE(ABORT,'Evidencia solo para pendientes'); END;
CREATE TABLE evidencia_auxiliar (
    lote_id TEXT NOT NULL REFERENCES lotes_historial(id),
    archivo TEXT NOT NULL, fila INTEGER NOT NULL CHECK(fila>=2),
    contenido_json TEXT NOT NULL CHECK(json_valid(contenido_json)),
    PRIMARY KEY(lote_id,archivo,fila)
) STRICT;
CREATE INDEX historial_fecha ON historial_analitico(fecha_observada,tipo_confirmado);
CREATE VIEW v_historial_bruto AS SELECT h.* FROM historial_analitico h
JOIN uso_analitico u USING(registro_origen_id)
WHERE h.estado_validacion='ACEPTADO' AND u.uso_analitico='ANALITICO_BRUTO';
