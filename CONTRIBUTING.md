# Desarrollo local

City mantiene un único monorepositorio. El objetivo es preservar el comportamiento financiero y trabajar exclusivamente con fixtures ficticias.

1. Parta de main y cree una rama feature/nombre o fix/nombre para el cambio.
2. Use una carpeta de trabajo separada de cualquier instalación personal. No copie configuración efectiva, libros, recibos, registros, archivos Excel, respaldos ni tokens.
3. Mantenga el motor determinista separado de las propuestas de IA. No altere migraciones ya aplicadas ni degrade las guardas de autorización.
4. Añada o actualice pruebas sintéticas y documentación cuando proceda.
5. Revise los archivos individualmente, actualice la lista de rutas de config/archivos_repo.txt cuando corresponda y ejecute python -B scripts/verificar_seguridad.py --con-git en un árbol limpio, sin entornos virtuales dentro de él.
6. Ejecute las pruebas pertinentes descritas en README.md. No declare una prueba como realizada si no se ejecutó.
7. Verifique git status, git diff y los cambios preparados antes de cada commit. Nunca publique datos privados.

Para informar errores, describa pasos de reproducción con datos sintéticos. Las vulnerabilidades deben comunicarse de forma privada, según SECURITY.md. El código propio está bajo MIT, según LICENSE; conservar los avisos de licencia y respetar las condiciones de los componentes de terceros.
