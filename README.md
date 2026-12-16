<div align="center">

# Gentle Shell GPUI para AUR

![Proyecto no oficial](https://img.shields.io/badge/proyecto-NO_OFICIAL-E5484D?style=for-the-badge)
[![Arch Linux x86_64](https://img.shields.io/badge/Arch_Linux-x86__64-1793D1?style=for-the-badge&logo=archlinux&logoColor=white)](https://archlinux.org/)
[![Autor original: Gentleman Programming](https://img.shields.io/badge/autor_original-Gentleman_Programming-F095C8?style=for-the-badge&logo=github&logoColor=white)](https://github.com/Gentleman-Programming)

[![AUR bin](https://img.shields.io/aur/version/gentle-shell-gpui-bin?style=for-the-badge&logo=archlinux&logoColor=white&label=AUR%20bin&color=3FB950)](https://aur.archlinux.org/packages/gentle-shell-gpui-bin)
[![AUR git](https://img.shields.io/aur/version/gentle-shell-gpui-git?style=for-the-badge&logo=git&logoColor=white&label=AUR%20git&color=F78166)](https://aur.archlinux.org/packages/gentle-shell-gpui-git)

</div>

> [!CAUTION]
> **Este es un proyecto comunitario y NO oficial.** No tiene relación directa con [Gentleman Programming](https://github.com/Gentleman-Programming), ni está afiliado, patrocinado o respaldado por su autor.
>
> Este repositorio solo automatiza el empaquetado y la publicación en AUR para instalar la app en Arch Linux, en dos variantes: `bin` (binarios de la última release) y `git` (compilada desde `main`).

> [!IMPORTANT]
> **Todo el crédito de la aplicación es de [Gentleman Programming](https://github.com/Gentleman-Programming)** (Alan Buscaglia), su autor original. Repositorios originales:
>
> - 🖥️ [gentle-shell-gpui](https://github.com/Gentleman-Programming/gentle-shell-gpui): la app de escritorio que se empaqueta aquí
> - 🐚 [gentle-shell](https://github.com/Gentleman-Programming/gentle-shell): Gentle Shell, la herramienta sobre la que funciona la app
>
> Los nombres, marcas y logotipos pertenecen a su autor. Ver [TRADEMARKS.md](https://github.com/Gentleman-Programming/gentle-shell/blob/main/TRADEMARKS.md).

> [!TIP]
> ¿Encontraste un error? Si es de la **instalación o el paquete**, repórtalo [en este repo](https://github.com/alvarosdev/gentle-shell-gpui-aur/issues). Si es de la **app**, repórtalo en el [repo original](https://github.com/Gentleman-Programming/gentle-shell-gpui/issues). Y si te gusta, ⭐ déjale una estrella al [proyecto original](https://github.com/Gentleman-Programming/gentle-shell-gpui).

Recetas comunitarias para instalar [Gentle Shell GPUI](https://github.com/Gentleman-Programming/gentle-shell-gpui) en Arch Linux x86_64. Ambas incluyen la aplicación, el servidor, el lanzador de escritorio y el icono. Elige una de las dos porque instalan los mismos ejecutables.

| Paquete | Origen | Actualización |
| --- | --- | --- |
| `gentle-shell-gpui-bin` | Binarios de la última release estable de GitHub | El workflow puede publicar versiones nuevas cada día a las 10:37 UTC. |
| `gentle-shell-gpui-git` | Rama `main` del proyecto original | Cada compilación con fuentes actualizadas obtiene el último commit. Publica la receta al crear el paquete y cuando cambie el empaquetado. |

## Probar localmente

Necesitas Bash, Python 3.11 o posterior, Git y curl. El script usa `makepkg` para generar los metadatos y `vercmp` al publicar. Si falta alguna de estas herramientas utiliza Docker con la imagen de Arch fijada en [arch-image](packaging/aur/arch-image). Ejecuta este comando desde la raíz del repositorio.

```bash
./packaging/aur/publish.sh both
```

Puedes sustituir `both` por `bin` o `git`. Revisa los directorios generados en `out/`. Para construir un paquete en Arch, instala `base-devel` y ejecuta `makepkg -s` como usuario normal desde el directorio correspondiente. La variante de desarrollo compila Rust en el equipo del usuario.

En Linux x86_64 puedes ejecutar las pruebas unitarias sin red. Para probar también la publicación, genera primero ambas recetas como se indica arriba. La segunda prueba consulta GitHub y redirige los envíos a repositorios Git temporales. Si alcanzas el límite de consultas anónimas, instala GitHub CLI y configura `GH_TOKEN` para autenticar las peticiones a la API.

```bash
python3 -m unittest discover -s packaging/aur -v
./packaging/aur/test-publish.sh
```

## Uso del paquete instalado

Actualiza la aplicación con tu gestor de AUR. El actualizador interno intenta sustituir los ejecutables de `/usr/bin`, que administra Pacman. Al iniciar la aplicación por primera vez, el asistente comprueba Node.js, npm y Gentle Shell. Consulta la [guía de instalación de upstream](https://github.com/Gentleman-Programming/gentle-shell-gpui/blob/main/docs/install.md) para configurar los agentes.

Los paquetes indican dependencias opcionales para la integración con Git, XWayland y los códecs de vídeo. Para fondos WebM instala `gst-plugins-good`. Para H.264 y HEVC añade `gst-libav`.

### Actualizar y acelerar el paquete de desarrollo

Los gestores de AUR detectan las nuevas versiones de `-bin` y las revisiones del empaquetado comparando la versión instalada con la publicada en AUR. Para que también comprueben si avanzó `main` de upstream para `-git`, actualiza con el comando del gestor que uses.

```bash
paru -Syu --devel
yay -Syu --devel
```

Con `--devel`, el gestor compara el commit remoto con el que registró al instalar el paquete. Cuando reconstruye `-git`, `pkgver()` calcula la versión a partir del commit descargado. Si migraste de gestor y tus paquetes de desarrollo aún no están registrados, puedes inicializar el seguimiento con `paru --gendb` o `yay --gendb`.

Para conservar el árbol de fuentes y los artefactos de Cargo con `paru`, usa `paru -S --keepsrc gentle-shell-gpui-git` en las compilaciones que quieras acelerar.

Para conservar los artefactos intermedios incluso cuando `makepkg` limpia el árbol de fuentes, usa una [caché de Cargo](https://doc.rust-lang.org/cargo/reference/build-cache.html) fuera de ese árbol. Reutiliza la misma ruta cada vez que reconstruyas el paquete.

```bash
env CARGO_BUILD_BUILD_DIR="$HOME/.cache/gentle-shell-gpui-build" paru -S gentle-shell-gpui-git
env CARGO_BUILD_BUILD_DIR="$HOME/.cache/gentle-shell-gpui-build" yay -S gentle-shell-gpui-git
```

La primera compilación llena la caché y tarda lo habitual. Las siguientes reutilizan los artefactos que sigan siendo válidos. La caché ocupa espacio en disco y se puede borrar para recuperar espacio o forzar una compilación desde cero.

## Publicar desde GitHub

1. Genera una clave SSH Ed25519 dedicada a la automatización. Registra la pública en una [cuenta de AUR](https://aur.archlinux.org/) con permisos de mantenimiento. El primer push registra un nombre disponible. La clave tiene los permisos de esa cuenta.
2. Crea el entorno `aur` en **Settings → Environments**. Limita los despliegues a la rama `main` y guarda la clave privada sin contraseña como secreto del entorno `AUR_SSH_PRIVATE_KEY`. Para publicación desatendida, deja el entorno sin revisores obligatorios. Restringe quién puede modificar la rama y los workflows.
3. En **Actions → AUR packages → Run workflow**, elige `main` y `both`. Ejecuta primero con `publish` desactivado y revisa el artefacto `aur-recipes`. Cada PR hacia `main` y cada push a esa rama ejecutan las pruebas unitarias, ShellCheck, actionlint y la prueba de publicación sobre repositorios temporales.
4. Activa `publish` en una ejecución manual para publicar ambas recetas. Puedes reintentar una sola variante. Si una ya está actualizada, se omite.
5. Para actualizar `-bin` automáticamente, define la variable **del repositorio** `AUR_PUBLISH=true` en **Settings → Secrets and variables → Actions → Variables**. La ejecución diaria compara primero la versión y el SHA-256 del binario oficial con los publicados en AUR. Si coinciden, termina sin descargar los archivos de la release ni generar la receta. Los cambios solo de `pkgrel` requieren publicación manual. Los lunes a las 09:17 UTC se comprueba también la compilación de `-git` sin publicarla. Desactiva la variable para pausar ambas tareas.

También puedes publicar desde tu equipo con `./packaging/aur/publish.sh both --publish`. Usa tu identidad Git y la clave cargada en `ssh-agent`. El script comprueba la [huella Ed25519 de AUR](https://aur.archlinux.org/) mediante el archivo `packaging/aur/known_hosts`.

## Verificación y mantenimiento

El workflow valida la versión, el SHA-256 de GitHub, el archivo `SHA256SUMS`, la integridad de gzip, el contenido del tar y los segmentos ELF. Comprueba la licencia declarada en Cargo y exige revisión si aparece un archivo de licencia en la raíz de upstream. La integridad de una release nueva depende de la cuenta de upstream y de GitHub.

El CI comprueba las recetas en contenedores Arch limpios, sin credenciales de publicación. En los PR construye `-bin` y valida `-git` con `makepkg --nobuild`. Para `-git` comprueba la descarga y la preparación de las fuentes, valida el lanzador y verifica que el icono existe. En los pushes a `main`, las ejecuciones manuales y el cron semanal se compila `-git` cuando está seleccionado. El CI usa el mismo commit de upstream para comprobar la licencia, preparar o compilar `-git` y volver a comprobar la licencia antes de publicar. La receta publicada sigue apuntando a `main`.

Al construir un paquete completo, el CI comprueba los dos ejecutables, valida el lanzador, decodifica el PNG y analiza el paquete con `namcap`. Los avisos quedan en el registro y los errores bloquean la publicación. El comando local `publish.sh` prepara las recetas sin ejecutar esta prueba de construcción.

El job de publicación regenera las recetas desde el mismo commit de este repositorio y vuelve a comprobar la versión y el hash. Antes del primer envío valida todas las recetas elegidas contra AUR. Solo envía los archivos de empaquetado a la rama `master` de cada repositorio. Los envíos son independientes. Si falla la red tras el primero, reintenta la operación y se omitirán las recetas que ya coincidan.

Si cambia el hash de una versión publicada o la versión retrocede, la publicación se detiene. Investiga el cambio en upstream. Para corregir una receta con el mismo `pkgver`, aumenta `pkgrel`. En `PKGBUILD.bin` coloca primero la versión y el hash de la release que quieres corregir. Las versiones posteriores vuelven a `pkgrel=1`. En `PKGBUILD.git`, actualiza la versión de referencia al modificar la receta. Los commits de desarrollo por sí solos se recogen al recompilar.

## Licencias

Las recetas, los scripts y el workflow se distribuyen bajo [0BSD](LICENSE), de acuerdo con la [guía de empaquetado de Arch](https://wiki.archlinux.org/title/Arch_package_guidelines#Licenses). La aplicación declara [MIT en su manifiesto](https://github.com/Gentleman-Programming/gentle-shell-gpui/blob/main/Cargo.toml). La versión v0.1.36 carece de un archivo de licencia en la raíz y en el tarball. Incluimos el [texto MIT con atribución al proyecto](packaging/aur/LICENSE.gpui) preparado para estos paquetes. Los nombres y logotipos se rigen por el [aviso de marcas de upstream](https://github.com/Gentleman-Programming/gentle-shell-gpui#license).
