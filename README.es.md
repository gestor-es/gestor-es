[English](README.md) | [Русский](README.ru.md) | Español

# gestor

Un gestor local para autónomos y SL en España: facturas, gastos, IVA/IRPF/Beckham/SL, RETA y calendario de presentaciones. Un solo usuario, en local, sin dependencias (Python 3.12+, stdlib). Calcula sus declaraciones y explica cada importe con la norma; la presentación la hace usted.

> **Estado: alfa.** gestor calcula y explica; no es asesoramiento fiscal y no presenta nada. Compruebe cada cifra en la Sede antes de firmar.
> Cubre: autónomo (IRPF general o régimen Beckham) y una SL de un solo socio con ingresos por servicios. Escalas autonómicas del IRPF: Comunitat Valenciana, Asturias, Madrid, Cataluña, Andalucía y Galicia; las demás comunidades usan la escala estatal como aproximación, y la pantalla lo indica. Los plazos se trasladan por fines de semana y festivos nacionales; los festivos autonómicos y locales no se tienen en cuenta. Los modelos 100, 151 y 200 son estimaciones. Los ficheros para «Importar» aún no se han validado en la Sede real. No cubre: importación bancaria, contabilidad completa de la SL (libro diario, cuentas anuales), Verifactu.

Todo está en inglés, ruso y español: la interfaz, las fichas de fuentes jurídicas, la base de conocimiento y la documentación. Puede cambiar el idioma de la interfaz en el menú del perfil o en «Cuestionario». El idioma se guarda en cada perfil. El servidor MCP responde en el mismo idioma.

## Empiece con su agente

Pegue esto en Claude Code o Codex. El agente instala gestor y le guía en la primera sesión, una pregunta cada vez.

```text
Instala gestor desde https://github.com/gestor-es/gestor-es y guíame en la primera sesión. Háblame en español.
1. Clónalo en ~/gestor-es. gestor necesita Python 3.12+: si python3 es más antiguo, ayúdame a instalar uno nuevo y úsalo abajo.
2. En ~/gestor-es arranca la interfaz para que siga funcionando cuando salgas:
   nohup python3 -m gestor > gestor.log 2>&1 &
   Luego dame el enlace http://127.0.0.1:8765.
3. Conecta el servidor MCP de gestor para tu programa con el comando de la sección del README
   «Ayuda en la Sede desde Claude Code o Codex», ejecutado desde ~/gestor-es.
4. Dime que te reinicie en ~/gestor-es para que se cargue el servidor (`claude --continue` o `codex resume --last`)
   y que escriba «continúa». Después sigue las instrucciones First session del servidor gestor.
No presentes, firmes ni pagues nada. No me pidas el PIN de Cl@ve, contraseñas ni la clave del certificado.
```

Sesiones siguientes: en Claude Code escriba `/mcp__gestor__start`; en Codex escriba «empieza con gestor». El agente indica el plazo más cercano y qué hace falta para él.

## Ejecutarlo usted mismo

```bash
python3 -m gestor                      # http://127.0.0.1:8765, datos en ~/.gestor
python3 -m gestor --data ~/gestor-data --port 8800
python3 -m unittest tests.test_tax -v  # el motor frente a los ejemplos de kb/
```

- `gestor/tax.py` — motor: 303, 349, 347, 390, 130, 100, 151, 202, 111, 115, 200, RETA, calendario, avisos.
- `gestor/web.py` — interfaz (HTML generado en el servidor, sin frameworks ni compilación), `gestor/db.py` — SQLite, un archivo por perfil.
- [`kb/`](kb/) — base de conocimiento con fuentes (BOE, AEAT, TGSS), revisada a 08.10.2026: [IVA y facturación](kb/iva-facturacion.md), [IRPF de autónomos](kb/irpf-autonomo.md), [régimen Beckham](kb/beckham.md), [RETA](kb/reta.md), [Sociedad Limitada](kb/sociedad-limitada.md), [visados y residencia](kb/visados.md), [calendario de presentaciones](kb/calendario-presentacion.md). Son los originales: citan la norma en su redacción literal y son la fuente de verdad. Traducciones: [`kb/en/`](kb/en/), [`kb/ru/`](kb/ru/).
- `gestor/sources/*.json` — fuentes jurídicas: cita original del BOE/AEAT/DGT en español, traducción, qué significa, estado (literal en el texto / interpretación / discutido), práctica. En la interfaz: el signo § en cada importe, una explicación con la norma bajo cada campo, «Perfil» con las conclusiones de gestor sobre su situación y la página «Fuentes». `python3 -m unittest tests.test_sources` comprueba que cada § lleva a una entrada completa.
- [`docs/use-cases.md`](docs/use-cases.md) — qué hace el servicio y qué no hace.
- [`docs/onboarding.md`](docs/onboarding.md) — el orden canónico de alta en gestor: qué documentos subir, qué preguntar, qué aclarar.
- [`docs/glosario-aeat.md`](docs/glosario-aeat.md) — los términos de la AEAT que usa gestor, con la página de la AEAT de cada uno.
- [`docs/explainer.html`](docs/explainer.html) — cómo funciona gestor, con un perfil ficticio: sus partes, el recorrido de una factura y un trimestre calculado. Ábralo en el navegador después de clonar.

Copia de seguridad: detenga gestor y cualquier agente que use su servidor MCP; después copie la carpeta de datos completa (`*.db`, `receipts/`, `sede/`). Restaure la copia en una carpeta nueva y ábrala con `--data` para comprobarla. Factura en PDF: «Imprimir / PDF» en el navegador.
Las cifras son un cálculo con los datos que usted introduce. La presentación la hace usted en la Sede electrónica de la AEAT.

## Dónde se guardan los datos

Todo queda en su ordenador. gestor no tiene servidor, cuenta ni sincronización.

- El clon del repositorio solo contiene código. Los datos están en `~/.gestor` (o en la carpeta de `--data`): un archivo SQLite por perfil (`main.db`, …), los justificantes subidos en `receipts/` y los archivos para la Sede en `sede/<perfil>/`. La interfaz web y el servidor MCP usan la misma carpeta.
- La interfaz solo responde en 127.0.0.1. Otros equipos de la red no la ven.
- Única petición a internet: el tipo de cambio del BCE para una factura en moneda extranjera (solo la moneda y la fecha). Sin red, introduzca el tipo a mano.
- El extracto bancario y los datos que su agente lee por MCP pasan por el proveedor del modelo (Claude, Codex). gestor no guarda el extracto.
- Los archivos no están cifrados. Active el cifrado del disco (FileVault en macOS, BitLocker en Windows).
- `git pull` actualiza solo el código; los datos se quedan. Haga una copia de seguridad antes de actualizar: todavía no hay migraciones del esquema de la base de datos.

## Ayuda en la Sede desde Claude Code o Codex

`gestor/mcp.py` es un servidor MCP por stdio para todos los perfiles de la carpeta de datos (`profiles`, `profile_create`, el argumento `profile` en cada herramienta). Lee: el cuestionario (`profile`), clientes, facturas y gastos (`books`), las declaraciones del año con plazo y estado (`declarations`) y una declaración en formato Sede con notas § y archivo para «Importar» en `<data>/sede/<perfil>/` (`declaration`). Escribe, después de su «sí» explícito: el cuestionario (`profile_update`), clientes (`client_save`), gastos (`expense_save`, `expense_delete`), borradores de facturas (`invoice_draft_save`, `invoice_draft_delete`) y marcas de presentación (`filing_mark`, `filing_unmark`). No emite facturas: el número se asigna en la interfaz. Prompt `start`: la primera sesión o el plazo más cercano. Mientras el cuestionario no tenga nombre, NIE/NIF y fecha de alta, `declarations` da solo los plazos próximos, sin importes, y el agente le guía por el [alta en gestor](docs/onboarding.md). La suscripción es suya, en su propio programa. gestor no guarda claves.

Para explicar: `situation` da lo mismo que la página «Perfil» (régimen y comunidad, qué declaraciones presenta y cuáles no, con el motivo y la norma, avisos, diferencias con el certificado de situación censal, normas que son interpretación o discutidas), y `sources` abre la ficha de una norma por su id. `invoice_paid` pone la fecha de cobro de una factura emitida.

Prompt `statement`: dé al agente su extracto bancario (CSV o Excel). Coteja los cobros con las facturas y los cargos con los gastos, pregunta solo por los dudosos y propone clientes, borradores de facturas y gastos. gestor no guarda el extracto. Las páginas «Facturas» y «Gastos» se lo recuerdan.

La página «Resumen» tiene un bloque «Qué puede hacer su agente» con estos comandos. Está abierto para un perfil nuevo y plegado cuando el cuestionario ya tiene nombre, NIE/NIF y fecha de alta. Al final de `start`, el agente también enumera qué más puede hacer.

```bash
claude mcp add -s user gestor -e PYTHONPATH=$PWD -- python3 -m gestor.mcp --entity main
codex mcp add gestor --env PYTHONPATH=$PWD -- python3 -m gestor.mcp --entity main
claude --chrome   # Claude in Chrome: el agente trabaja en su Chrome, donde usted ha iniciado sesión en la Sede
```

El agente abre el formulario, carga el archivo o escribe las casillas, pulsa «Validar declaración» y compara la pantalla con gestor. No pulsa «Presentar declaración» ni «Firmar y enviar»: esta regla está en `INSTRUCTIONS`. Firma usted.
