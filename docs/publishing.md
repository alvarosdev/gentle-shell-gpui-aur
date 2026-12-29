# Publicar en AUR

## Publicación manual

Antes de publicar, ejecuta `./packaging/aur/publish.sh both --check`. El comando genera las recetas y consulta AUR por HTTPS. Muestra las versiones y el diff de cada cambio pendiente. Devuelve un código de error si la receta entra en conflicto con la versión publicada o si falla la consulta. Para revisar una sola variante, sustituye `both` por `bin` o `git`.

[AUR packages](../.github/workflows/publish.yml) acepta llamadas de otros workflows (`workflow_call`) y ejecuciones manuales (`workflow_dispatch`). Elige `package` entre `both`, `bin` y `git`. El parámetro booleano `publish` es `false` por defecto. Las ejecuciones manuales hacen una compilación completa de `-git` si está seleccionado.

1. Genera una clave SSH Ed25519 dedicada a la automatización. Registra la pública en una [cuenta de AUR](https://aur.archlinux.org/) con permisos de mantenimiento. El primer push registra un nombre disponible. La clave tiene los permisos de esa cuenta.
2. Crea el entorno `aur` en **Settings → Environments**. Limita los despliegues a la rama `main` y guarda la clave privada sin contraseña como secreto del entorno `AUR_SSH_PRIVATE_KEY`. Para publicación desatendida, deja el entorno sin revisores obligatorios. Restringe quién puede modificar la rama y los workflows.
3. En **Actions → AUR packages → Run workflow**, elige `main` y `both`. Ejecuta primero con `publish` desactivado y revisa el artefacto `aur-recipes`.
4. Activa `publish` en una ejecución manual para publicar ambas recetas. Puedes reintentar una sola variante. Si una ya está actualizada, se omite.

También puedes publicar desde tu equipo con `./packaging/aur/publish.sh both --publish`. Usa tu identidad Git y la clave cargada en `ssh-agent`. El script comprueba la [huella Ed25519 de AUR](https://aur.archlinux.org/) mediante el archivo [`known_hosts`](../packaging/aur/known_hosts).

## Automatización

Define la variable del repositorio `AUR_PUBLISH=true` en **Settings → Secrets and variables → Actions → Variables** para habilitar ambas tareas programadas.

- [Update AUR binary](../.github/workflows/update-bin.yml) se ejecuta todos los días a las 10:37 UTC. Compara la versión y el SHA-256 del binario oficial con los publicados en AUR. Si coinciden, termina sin descargar los archivos de la release ni generar la receta. Los cambios que solo afectan a `pkgrel` se publican manualmente. Si la tarea falla, abre un issue con el enlace a la ejecución y lo cierra cuando vuelve a terminar bien.
- [Check AUR development build](../.github/workflows/check-git.yml) compila `-git` los lunes a las 09:17 UTC. Esta tarea nunca publica. Si fallan dos comprobaciones semanales consecutivas, el resumen de Actions enlaza la anterior y añade una anotación de error. La receta pública de `-git` sigue la rama `main` de upstream.

GitHub desactiva las tareas programadas tras 60 días sin actividad en un repositorio público. Para evitarlo, `Update AUR binary` vuelve a habilitar ambos workflows en cada ejecución, salvo que alguien los haya desactivado manualmente.

En las compilaciones completas de `-git` desde `main`, Actions guarda las descargas y archivos intermedios de Cargo. La clave incluye la arquitectura, el compilador de Rust, la imagen de Arch, la receta, el script de validación y el contenido de `Cargo.lock`. El resumen indica si se pudo reutilizar la caché.

## Verificaciones y revisiones

El job de publicación regenera las recetas desde el mismo commit de este repositorio y vuelve a comprobar la versión y el hash. Antes del primer envío valida todas las recetas elegidas contra AUR. Solo envía los archivos de empaquetado a la rama `master` de cada repositorio. Los envíos son independientes. Si falla la red tras el primero, reintenta la operación y se omitirán las recetas que ya coincidan.

Si cambia el hash de una versión publicada o la versión retrocede, la publicación se detiene. Investiga el cambio en upstream. Para corregir una receta con el mismo `pkgver`, aumenta `pkgrel`. En `PKGBUILD.bin` coloca primero la versión y el hash de la release que quieres corregir. Las versiones posteriores vuelven a `pkgrel=1`. En `PKGBUILD.git`, actualiza la versión de referencia al modificar la receta. Los commits de desarrollo por sí solos se recogen al recompilar.

### Cambios en el tarball de upstream

La preparación ignora los archivos adicionales inofensivos y muestra sus nombres en el registro. Se detiene con `Unexpected archive header` si el tar usa encabezados extendidos, por ejemplo los que genera `tar --format=posix`, porque Python y `bsdtar` pueden interpretarlos de forma distinta. Revisa cómo se generó la release antes de ampliar los formatos aceptados.

### Cambios de licencia en upstream

La preparación compara el archivo `LICENSE` de upstream con [`LICENSE.gpui`](../packaging/aur/LICENSE.gpui), la copia revisada. Acepta sin intervención los cambios de espaciado y de los años del copyright, por ejemplo `2026-2027`. La receta `-bin` generada incluye el `LICENSE` exacto del tag de la release y su SHA-256, o la copia revisada si el tag no tiene ese archivo. La receta `-git` incluye siempre la copia revisada e instala también el `LICENSE` del checkout como `LICENSE.upstream`.

La preparación se detiene con `Review the upstream license files` si cambia cualquier otro texto, incluido el titular, o si aparece otro archivo de licencia en la raíz. También se detiene si Cargo deja de declarar MIT. Las publicaciones afectadas quedan bloqueadas hasta completar la revisión.

1. Lee los cambios y confirma que la licencia sigue permitiendo distribuir los paquetes.
2. Si solo cambió `LICENSE`, copia el archivo de upstream en `packaging/aur/LICENSE.gpui` sin modificarlo. Actualiza su SHA-256 en `PKGBUILD.bin` y `PKGBUILD.git`, y aumenta `pkgrel` en `PKGBUILD.git`. Sin ese aumento, la publicación de `-git` se detiene por conflicto con la receta publicada.
3. Si cambió el tipo de licencia o hay más archivos, adapta también `license=()`, las recetas y la comprobación de `prepare.py`.
