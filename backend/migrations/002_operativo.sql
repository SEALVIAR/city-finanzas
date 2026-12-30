-- Convención: débito positivo; crédito negativo. Cada asiento suma cero.
CREATE TABLE cuentas (
    id TEXT PRIMARY KEY NOT NULL, nombre TEXT NOT NULL,
    clase TEXT NOT NULL CHECK(clase IN ('ACTIVO','PASIVO','INGRESO','GASTO','PATRIMONIO')),
    tipo TEXT NOT NULL CHECK(
      (clase='ACTIVO' AND tipo IN ('EFECTIVO','BANCO','BILLETERA','AHORRO','PRESTAMOS_POR_COBRAR')) OR
      (clase='PASIVO' AND tipo IN ('TARJETA','DEUDAS_POR_PAGAR')) OR
      (clase='INGRESO' AND tipo='INGRESO') OR (clase='GASTO' AND tipo='GASTO') OR
      (clase='PATRIMONIO' AND tipo='AJUSTE_APERTURA')),
    moneda TEXT NOT NULL DEFAULT 'COP' CHECK(moneda='COP'),
    cuenta_padre_id TEXT REFERENCES cuentas(id), permite_movimientos INTEGER NOT NULL DEFAULT 1 CHECK(permite_movimientos IN (0,1)),
    activa INTEGER NOT NULL DEFAULT 1 CHECK(activa IN (0,1)), fecha_creacion TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK(cuenta_padre_id IS NULL OR cuenta_padre_id<>id)
) STRICT;
CREATE TABLE categorias (
    id TEXT PRIMARY KEY NOT NULL, nombre TEXT NOT NULL, tipo TEXT NOT NULL CHECK(tipo IN ('INGRESO','GASTO')), padre_id TEXT REFERENCES categorias(id), activa INTEGER NOT NULL DEFAULT 1 CHECK(activa IN (0,1)),
    CHECK(padre_id IS NULL OR padre_id<>id)
) STRICT;
CREATE TABLE presupuestos (
    categoria_id TEXT NOT NULL REFERENCES categorias(id), periodo TEXT NOT NULL CHECK(length(periodo)=7 AND substr(periodo,6,2) BETWEEN '01' AND '12'),
    limite_centavos INTEGER NOT NULL CHECK(limite_centavos>=0), PRIMARY KEY(categoria_id,periodo)
) STRICT;
CREATE TABLE obligaciones (
    id TEXT PRIMARY KEY NOT NULL, cuenta_id TEXT NOT NULL REFERENCES cuentas(id),
    clase TEXT NOT NULL CHECK(clase IN ('POR_COBRAR','POR_PAGAR','COMPRA_CREDITO')),
    descripcion TEXT NOT NULL, contraparte TEXT, principal_original INTEGER CHECK(principal_original>=0),
    fecha_origen TEXT, fecha_vencimiento TEXT, estado TEXT NOT NULL DEFAULT 'ACTIVA' CHECK(estado IN ('ACTIVA','EN_REVISION','CANCELADA')),
    UNIQUE(id,cuenta_id)
) STRICT;
CREATE TRIGGER obligacion_clase BEFORE INSERT ON obligaciones WHEN NOT EXISTS(
    SELECT 1 FROM cuentas WHERE id=NEW.cuenta_id AND (
        (tipo='PRESTAMOS_POR_COBRAR' AND NEW.clase='POR_COBRAR') OR
        (tipo='DEUDAS_POR_PAGAR' AND NEW.clase IN ('POR_PAGAR','COMPRA_CREDITO')) OR
        (tipo='TARJETA' AND NEW.clase='COMPRA_CREDITO')))
BEGIN SELECT RAISE(ABORT,'Cuenta incompatible con obligacion'); END;
CREATE TABLE cuotas (
    obligacion_id TEXT NOT NULL REFERENCES obligaciones(id), numero INTEGER NOT NULL CHECK(numero>0),
    vencimiento TEXT NOT NULL, principal_centavos INTEGER NOT NULL CHECK(principal_centavos>=0),
    interes_centavos INTEGER CHECK(interes_centavos>=0), otros_cargos_centavos INTEGER CHECK(otros_cargos_centavos>=0),
    PRIMARY KEY(obligacion_id,numero)
) STRICT;
CREATE TABLE corte (
    id INTEGER PRIMARY KEY CHECK(id=1), fecha TEXT NOT NULL, fecha_hora_utc TEXT NOT NULL,
    evidencia TEXT NOT NULL CHECK(length(trim(evidencia))>0), creado_utc TEXT NOT NULL,
    estado TEXT NOT NULL DEFAULT 'ACTIVO' CHECK(estado='ACTIVO'), apertura_id TEXT UNIQUE REFERENCES movimientos(id) DEFERRABLE INITIALLY DEFERRED
) STRICT;
CREATE TABLE verificaciones_saldo (
    id TEXT PRIMARY KEY NOT NULL, corte_id INTEGER NOT NULL REFERENCES corte(id),
    cuenta_id TEXT NOT NULL REFERENCES cuentas(id), obligacion_id TEXT,
    saldo_observado INTEGER NOT NULL, fecha_observacion TEXT NOT NULL,
    referencia_evidencia TEXT NOT NULL CHECK(length(trim(referencia_evidencia))>0),
    estado TEXT NOT NULL CHECK(estado='VERIFICADO'),
    FOREIGN KEY(obligacion_id,cuenta_id) REFERENCES obligaciones(id,cuenta_id)
) STRICT;
CREATE UNIQUE INDEX verificacion_cuenta ON verificaciones_saldo(corte_id,cuenta_id) WHERE obligacion_id IS NULL;
CREATE UNIQUE INDEX verificacion_obligacion ON verificaciones_saldo(corte_id,obligacion_id) WHERE obligacion_id IS NOT NULL;
CREATE TABLE solicitudes_escritura (
    clave TEXT PRIMARY KEY NOT NULL, payload_json TEXT NOT NULL CHECK(json_valid(payload_json)),
    creado_utc TEXT NOT NULL, resultado_json TEXT NOT NULL CHECK(json_valid(resultado_json))
) STRICT;
CREATE TABLE movimientos (
    id TEXT PRIMARY KEY NOT NULL,
    solicitud_clave TEXT NOT NULL REFERENCES solicitudes_escritura(clave) DEFERRABLE INITIALLY DEFERRED,
    tipo TEXT NOT NULL CHECK(tipo IN ('APERTURA','INGRESO','GASTO','TRANSFERENCIA','COMPRA_CREDITO','PAGO_TARJETA',
      'PRESTAMO_OTORGADO','PRESTAMO_RECIBIDO','COBRO_PRINCIPAL','ABONO_PRINCIPAL','INTERES_PAGADO',
      'INTERES_RECIBIDO','CARGO_INTERES_COMISION','DEVOLUCION','AJUSTE','REVERSION','AHORRO_SEPARADO','COBRO_MIXTO','PAGO_MIXTO','CUOTAS')),
    fecha TEXT NOT NULL, creado_utc TEXT NOT NULL, descripcion TEXT NOT NULL,
    categoria_id TEXT REFERENCES categorias(id),
    relacionado_id TEXT REFERENCES movimientos(id),
    revierte_id TEXT UNIQUE REFERENCES movimientos(id),
    reemplaza_id TEXT UNIQUE REFERENCES movimientos(id),
    estado TEXT NOT NULL DEFAULT 'BORRADOR' CHECK(estado IN ('BORRADOR','CONTABILIZADO')),
    CHECK((tipo='REVERSION')=(revierte_id IS NOT NULL))
) STRICT;
CREATE TABLE efectos (
    movimiento_id TEXT NOT NULL REFERENCES movimientos(id), linea INTEGER NOT NULL CHECK(linea BETWEEN 1 AND 500),
    cuenta_id TEXT NOT NULL REFERENCES cuentas(id), obligacion_id TEXT, categoria_id TEXT REFERENCES categorias(id),
    importe_centavos INTEGER NOT NULL CHECK(importe_centavos<>0 AND importe_centavos BETWEEN -1000000000000000 AND 1000000000000000),
    PRIMARY KEY(movimiento_id,linea),
    FOREIGN KEY(obligacion_id,cuenta_id) REFERENCES obligaciones(id,cuenta_id)
) STRICT;
CREATE TABLE movimiento_origen (
    movimiento_id TEXT NOT NULL REFERENCES movimientos(id),
    registro_origen_id TEXT NOT NULL REFERENCES registros_origen(id),
    item TEXT NOT NULL, rol TEXT NOT NULL CHECK(rol IN ('PRINCIPAL','EVIDENCIA','DUPLICADO_CONFIRMADO')),
    PRIMARY KEY(movimiento_id,registro_origen_id,item,rol)
) STRICT;
CREATE UNIQUE INDEX origen_item_principal ON movimiento_origen(registro_origen_id,item) WHERE rol='PRINCIPAL';
CREATE TRIGGER origen_operativo BEFORE INSERT ON movimiento_origen
WHEN NOT EXISTS(SELECT 1 FROM registros_origen WHERE id=NEW.registro_origen_id AND fuente<>'EXCEL' AND estado_revision='ACEPTADO')
BEGIN SELECT RAISE(ABORT,'Origen no operativo'); END;
CREATE UNIQUE INDEX una_apertura ON movimientos(tipo) WHERE tipo='APERTURA';
CREATE TRIGGER movimiento_borrador BEFORE INSERT ON movimientos WHEN NEW.estado<>'BORRADOR'
BEGIN SELECT RAISE(ABORT,'Crear primero borrador'); END;
CREATE TRIGGER efecto_borrador BEFORE INSERT ON efectos
WHEN NOT EXISTS(SELECT 1 FROM movimientos WHERE id=NEW.movimiento_id AND estado='BORRADOR')
BEGIN SELECT RAISE(ABORT,'Asiento no editable'); END;
CREATE TRIGGER efecto_obligacion BEFORE INSERT ON efectos WHEN
 (SELECT tipo FROM cuentas WHERE id=NEW.cuenta_id)='PRESTAMOS_POR_COBRAR' AND NEW.obligacion_id IS NULL
BEGIN SELECT RAISE(ABORT,'Falta obligacion'); END;
CREATE TRIGGER sellar_movimiento BEFORE UPDATE OF estado ON movimientos
WHEN NEW.estado='CONTABILIZADO' AND OLD.estado='BORRADOR'
BEGIN
    SELECT CASE WHEN (SELECT count(*) FROM efectos WHERE movimiento_id=NEW.id)<2
        OR (SELECT sum(importe_centavos) FROM efectos WHERE movimiento_id=NEW.id)<>0
        THEN RAISE(ABORT,'Partida no balanceada') END;
    SELECT CASE WHEN NOT EXISTS(SELECT 1 FROM corte WHERE
       (NEW.tipo='APERTURA' AND NEW.fecha=fecha) OR (NEW.tipo<>'APERTURA' AND NEW.fecha>fecha))
       THEN RAISE(ABORT,'Fecha fuera del corte') END;
    SELECT CASE WHEN NOT EXISTS(SELECT 1 FROM movimiento_origen WHERE movimiento_id=NEW.id AND rol='PRINCIPAL')
       THEN RAISE(ABORT,'Falta origen principal') END;
    SELECT CASE WHEN NEW.tipo='APERTURA' AND NOT EXISTS(SELECT 1 FROM corte WHERE apertura_id=NEW.id)
       THEN RAISE(ABORT,'Apertura sin corte') END;
    SELECT CASE WHEN NEW.tipo='REVERSION' AND (
       NOT EXISTS(SELECT 1 FROM movimientos WHERE id=NEW.revierte_id AND estado='CONTABILIZADO' AND tipo NOT IN ('REVERSION','APERTURA') AND fecha=NEW.fecha)
       OR EXISTS(SELECT linea,cuenta_id,obligacion_id,categoria_id,importe_centavos FROM efectos WHERE movimiento_id=NEW.id
             EXCEPT SELECT linea,cuenta_id,obligacion_id,categoria_id,-importe_centavos FROM efectos WHERE movimiento_id=NEW.revierte_id)
       OR EXISTS(SELECT linea,cuenta_id,obligacion_id,categoria_id,-importe_centavos FROM efectos WHERE movimiento_id=NEW.revierte_id
             EXCEPT SELECT linea,cuenta_id,obligacion_id,categoria_id,importe_centavos FROM efectos WHERE movimiento_id=NEW.id))
       THEN RAISE(ABORT,'Reversion no exacta') END;
    SELECT CASE WHEN NEW.reemplaza_id IS NOT NULL AND NOT EXISTS(
       SELECT 1 FROM movimientos WHERE revierte_id=NEW.reemplaza_id AND estado='CONTABILIZADO' AND solicitud_clave=NEW.solicitud_clave)
       THEN RAISE(ABORT,'Reemplazo sin reversion conjunta') END;
END;
CREATE TRIGGER movimiento_no_editar BEFORE UPDATE ON movimientos
WHEN OLD.estado='CONTABILIZADO' OR NEW.estado<>'CONTABILIZADO'
 OR NEW.id IS NOT OLD.id OR NEW.tipo IS NOT OLD.tipo OR NEW.fecha IS NOT OLD.fecha
 OR NEW.solicitud_clave IS NOT OLD.solicitud_clave OR NEW.creado_utc IS NOT OLD.creado_utc
 OR NEW.descripcion IS NOT OLD.descripcion OR NEW.categoria_id IS NOT OLD.categoria_id
 OR NEW.relacionado_id IS NOT OLD.relacionado_id OR NEW.revierte_id IS NOT OLD.revierte_id OR NEW.reemplaza_id IS NOT OLD.reemplaza_id
BEGIN SELECT RAISE(ABORT,'Movimiento inmutable'); END;
CREATE TRIGGER movimiento_no_borrar BEFORE DELETE ON movimientos
BEGIN SELECT RAISE(ABORT,'Movimiento inmutable'); END;
CREATE TRIGGER efecto_no_editar BEFORE UPDATE ON efectos
BEGIN SELECT RAISE(ABORT,'Efecto inmutable'); END;
CREATE TRIGGER efecto_no_borrar BEFORE DELETE ON efectos
BEGIN SELECT RAISE(ABORT,'Efecto inmutable'); END;
CREATE TRIGGER corte_no_editar BEFORE UPDATE ON corte BEGIN SELECT RAISE(ABORT,'Corte inmutable'); END;
CREATE TRIGGER corte_no_borrar BEFORE DELETE ON corte BEGIN SELECT RAISE(ABORT,'Corte inmutable'); END;
CREATE TRIGGER cuenta_no_editar BEFORE UPDATE ON cuentas BEGIN SELECT RAISE(ABORT,'Cuenta inmutable en MVP'); END;
CREATE TRIGGER cuenta_no_borrar BEFORE DELETE ON cuentas BEGIN SELECT RAISE(ABORT,'Cuenta inmutable'); END;
CREATE TRIGGER obligacion_no_editar BEFORE UPDATE ON obligaciones BEGIN SELECT RAISE(ABORT,'Obligacion inmutable'); END;
CREATE TRIGGER obligacion_no_borrar BEFORE DELETE ON obligaciones BEGIN SELECT RAISE(ABORT,'Obligacion inmutable'); END;
CREATE TRIGGER solicitud_no_editar BEFORE UPDATE ON solicitudes_escritura BEGIN SELECT RAISE(ABORT,'Solicitud inmutable'); END;
CREATE TRIGGER solicitud_no_borrar BEFORE DELETE ON solicitudes_escritura BEGIN SELECT RAISE(ABORT,'Solicitud inmutable'); END;
CREATE INDEX efectos_cuenta ON efectos(cuenta_id,obligacion_id);
CREATE INDEX movimientos_fecha ON movimientos(fecha,estado);
CREATE INDEX movimientos_rel ON movimientos(relacionado_id);
CREATE VIEW v_efectos_contabilizados AS
SELECT m.id,m.tipo,m.fecha,e.categoria_id,m.relacionado_id,m.revierte_id,
   e.cuenta_id,e.obligacion_id,e.importe_centavos,c.clase,c.tipo AS tipo_cuenta
FROM movimientos m JOIN efectos e ON e.movimiento_id=m.id JOIN cuentas c ON c.id=e.cuenta_id
WHERE m.estado='CONTABILIZADO';
INSERT INTO cuentas(id,nombre,clase,tipo) VALUES
 ('sys:ingreso','Ingresos','INGRESO','INGRESO'),
 ('sys:gasto','Gastos','GASTO','GASTO'),
 ('sys:patrimonio','Contrapartida de apertura y ajustes','PATRIMONIO','AJUSTE_APERTURA');

CREATE TRIGGER efecto_categoria BEFORE INSERT ON efectos
WHEN NEW.categoria_id IS NOT NULL AND NOT EXISTS(
 SELECT 1 FROM categorias cat JOIN cuentas c ON c.id=NEW.cuenta_id WHERE cat.id=NEW.categoria_id AND cat.tipo=c.clase)
BEGIN SELECT RAISE(ABORT,'Categoria incompatible'); END;
CREATE TRIGGER efecto_cuenta BEFORE INSERT ON efectos
WHEN NOT EXISTS(SELECT 1 FROM cuentas WHERE id=NEW.cuenta_id AND permite_movimientos=1
  AND (activa=1 OR (SELECT tipo FROM movimientos WHERE id=NEW.movimiento_id)='REVERSION'))
BEGIN SELECT RAISE(ABORT,'Cuenta no contabilizable'); END;
CREATE TRIGGER cuenta_padre BEFORE INSERT ON cuentas WHEN NEW.cuenta_padre_id IS NOT NULL AND NOT EXISTS(
 SELECT 1 FROM cuentas WHERE id=NEW.cuenta_padre_id AND clase=NEW.clase AND permite_movimientos=0)
BEGIN SELECT RAISE(ABORT,'Padre debe ser agregador de misma clase'); END;
CREATE TRIGGER categoria_padre BEFORE INSERT ON categorias WHEN NEW.padre_id IS NOT NULL AND NOT EXISTS(
 SELECT 1 FROM categorias WHERE id=NEW.padre_id AND tipo=NEW.tipo)
BEGIN SELECT RAISE(ABORT,'Categoria padre incompatible'); END;
CREATE TRIGGER categoria_padre_update BEFORE UPDATE ON categorias WHEN
 NEW.id<>OLD.id OR NEW.tipo<>OLD.tipo OR (NEW.padre_id IS NOT NULL AND (
 NOT EXISTS(SELECT 1 FROM categorias WHERE id=NEW.padre_id AND tipo=NEW.tipo) OR
 EXISTS(WITH RECURSIVE padres(id) AS (SELECT NEW.padre_id UNION SELECT c.padre_id FROM categorias c JOIN padres p ON c.id=p.id WHERE c.padre_id IS NOT NULL) SELECT 1 FROM padres WHERE id=NEW.id)))
BEGIN SELECT RAISE(ABORT,'Categoria ciclica o cambio de tipo'); END;
CREATE TRIGGER presupuesto_gasto BEFORE INSERT ON presupuestos
WHEN NOT EXISTS(SELECT 1 FROM categorias WHERE id=NEW.categoria_id AND tipo='GASTO')
BEGIN SELECT RAISE(ABORT,'Presupuesto solo de gasto'); END;
CREATE TRIGGER presupuesto_gasto_update BEFORE UPDATE ON presupuestos
WHEN NOT EXISTS(SELECT 1 FROM categorias WHERE id=NEW.categoria_id AND tipo='GASTO')
BEGIN SELECT RAISE(ABORT,'Presupuesto solo de gasto'); END;
CREATE TRIGGER origen_mov_inmutable_u BEFORE UPDATE ON movimiento_origen BEGIN SELECT RAISE(ABORT,'Vinculo inmutable'); END;
CREATE TRIGGER origen_mov_inmutable_d BEFORE DELETE ON movimiento_origen BEGIN SELECT RAISE(ABORT,'Vinculo inmutable'); END;
CREATE TRIGGER verificacion_inmutable_u BEFORE UPDATE ON verificaciones_saldo BEGIN SELECT RAISE(ABORT,'Verificacion inmutable'); END;
CREATE TRIGGER verificacion_inmutable_d BEFORE DELETE ON verificaciones_saldo BEGIN SELECT RAISE(ABORT,'Verificacion inmutable'); END;
CREATE TABLE pendientes_operativos (
  clave TEXT PRIMARY KEY NOT NULL, origen_json TEXT NOT NULL CHECK(json_valid(origen_json)),
  propuesta_json TEXT NOT NULL CHECK(json_valid(propuesta_json)), motivo TEXT NOT NULL,
  fecha_registro_utc TEXT NOT NULL, estado TEXT NOT NULL CHECK(estado='PENDIENTE')
) STRICT;
CREATE TRIGGER pendiente_no_editar BEFORE UPDATE ON pendientes_operativos BEGIN SELECT RAISE(ABORT,'Conservar pendiente original'); END;
CREATE TRIGGER pendiente_no_borrar BEFORE DELETE ON pendientes_operativos BEGIN SELECT RAISE(ABORT,'Conservar pendiente original'); END;

CREATE TRIGGER origen_mov_solo_borrador BEFORE INSERT ON movimiento_origen WHEN
 NOT EXISTS(SELECT 1 FROM movimientos WHERE id=NEW.movimiento_id AND estado='BORRADOR')
BEGIN SELECT RAISE(ABORT,'Vincular origen antes de sellar'); END;
CREATE TRIGGER cuota_no_editar BEFORE UPDATE ON cuotas BEGIN SELECT RAISE(ABORT,'Calendario inmutable en MVP'); END;
CREATE TRIGGER cuota_no_borrar BEFORE DELETE ON cuotas BEGIN SELECT RAISE(ABORT,'Calendario inmutable en MVP'); END;
CREATE TABLE resoluciones_pendientes (
 clave_pendiente TEXT PRIMARY KEY NOT NULL REFERENCES pendientes_operativos(clave),
 solicitud_clave TEXT NOT NULL UNIQUE REFERENCES solicitudes_escritura(clave) DEFERRABLE INITIALLY DEFERRED,
 evidencia_origen_id TEXT NOT NULL REFERENCES registros_origen(id),
 fecha_resolucion_utc TEXT NOT NULL
) STRICT;
CREATE TRIGGER resolucion_no_editar BEFORE UPDATE ON resoluciones_pendientes BEGIN SELECT RAISE(ABORT,'Resolucion inmutable'); END;
CREATE TRIGGER resolucion_no_borrar BEFORE DELETE ON resoluciones_pendientes BEGIN SELECT RAISE(ABORT,'Resolucion inmutable'); END;
CREATE VIEW v_pendientes_operativos AS SELECT p.*,CASE WHEN r.clave_pendiente IS NOT NULL THEN 'RESUELTO' ELSE 'PENDIENTE' END AS estado_actual,
 r.solicitud_clave AS solicitud_resolucion FROM pendientes_operativos p LEFT JOIN resoluciones_pendientes r ON r.clave_pendiente=p.clave;
