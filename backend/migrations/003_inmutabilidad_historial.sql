-- Snapshots historicos inmutables. Cambios posteriores requieren nueva migracion.
CREATE TRIGGER lotes_historial_no_update BEFORE UPDATE ON lotes_historial BEGIN SELECT RAISE(ABORT,'Snapshot historico inmutable'); END;
CREATE TRIGGER lotes_historial_no_delete BEFORE DELETE ON lotes_historial BEGIN SELECT RAISE(ABORT,'Snapshot historico inmutable'); END;
CREATE TRIGGER registros_origen_no_update BEFORE UPDATE ON registros_origen BEGIN SELECT RAISE(ABORT,'Snapshot historico inmutable'); END;
CREATE TRIGGER registros_origen_no_delete BEFORE DELETE ON registros_origen BEGIN SELECT RAISE(ABORT,'Snapshot historico inmutable'); END;
CREATE TRIGGER historial_analitico_no_update BEFORE UPDATE ON historial_analitico BEGIN SELECT RAISE(ABORT,'Snapshot historico inmutable'); END;
CREATE TRIGGER historial_analitico_no_delete BEFORE DELETE ON historial_analitico BEGIN SELECT RAISE(ABORT,'Snapshot historico inmutable'); END;
CREATE TRIGGER uso_analitico_no_update BEFORE UPDATE ON uso_analitico BEGIN SELECT RAISE(ABORT,'Snapshot historico inmutable'); END;
CREATE TRIGGER uso_analitico_no_delete BEFORE DELETE ON uso_analitico BEGIN SELECT RAISE(ABORT,'Snapshot historico inmutable'); END;
CREATE TRIGGER evidencia_documental_no_update BEFORE UPDATE ON evidencia_documental BEGIN SELECT RAISE(ABORT,'Snapshot historico inmutable'); END;
CREATE TRIGGER evidencia_documental_no_delete BEFORE DELETE ON evidencia_documental BEGIN SELECT RAISE(ABORT,'Snapshot historico inmutable'); END;
CREATE TRIGGER evidencia_auxiliar_no_update BEFORE UPDATE ON evidencia_auxiliar BEGIN SELECT RAISE(ABORT,'Snapshot historico inmutable'); END;
CREATE TRIGGER evidencia_auxiliar_no_delete BEFORE DELETE ON evidencia_auxiliar BEGIN SELECT RAISE(ABORT,'Snapshot historico inmutable'); END;
