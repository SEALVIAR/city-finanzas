"use strict";
// Ejecutar por el verificador Python. No se utilizan paquetes npm, credenciales ni red.
const assert=require("node:assert/strict"),fs=require("node:fs");
assert.equal(process.versions.node,"24.24.0","VERSION_NODE_NO_COINCIDE");
console.log("Node.js "+process.versions.node);
const vectores=JSON.parse(fs.readFileSync(0,"utf8"));
require("../tests/automation/test_workflow.js");
require("../tests/automation/test_capture.js");
require("../tests/automation/test_contrato.js")(vectores);
console.log("AUTOMATIZACIONES_OFFLINE_OK: 60/60");
