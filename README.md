# Gentle Shell GPUI para AUR

Recetas comunitarias para instalar [Gentle Shell GPUI](https://github.com/Gentleman-Programming/gentle-shell-gpui) en Arch Linux x86_64. Ambas incluyen la aplicación, el servidor, el lanzador de escritorio y el icono. Elige una de las dos porque instalan los mismos ejecutables.

| Paquete | Origen | Actualización |
| --- | --- | --- |
| `gentle-shell-gpui-bin` | Binarios de la última release estable de GitHub | El workflow puede publicar versiones nuevas cada día a las 10:37 UTC. |
| `gentle-shell-gpui-git` | Rama `main` del proyecto original | Cada compilación con fuentes actualizadas obtiene el último commit. Publica la receta al crear el paquete y cuando cambie el empaquetado. |

## Probar localmente

Necesitas Bash, Python 3, Git, curl y makepkg. En equipos sin makepkg, el script usa Docker para generar los metadatos. Desde la raíz del repositorio ejecuta:

```bash
./packaging/aur/publish.sh both
```

Puedes sustituir `both` por `bin` o `git`. Revisa los directorios generados en `out/`. Para construir un paquete en Arch, instala `base-devel` y ejecuta `makepkg -s` como usuario normal desde el directorio correspondiente. La variante de desarrollo compila Rust en el equipo del usuario.

## Publicar desde GitHub

1. Genera una clave SSH Ed25519 dedicada a la automatización. Registra la pública en una [cuenta de AUR](https://aur.archlinux.org/) con permisos de mantenimiento. El primer push registra un nombre disponible. La clave tiene los permisos de esa cuenta.
2. Crea el entorno `aur` en **Settings → Environments**. Limita los despliegues a la rama `main` y guarda la clave privada sin contraseña como secreto del entorno `AUR_SSH_PRIVATE_KEY`. Para publicación desatendida, deja el entorno sin revisores obligatorios. Restringe quién puede modificar la rama y los workflows.
3. En **Actions → AUR packages → Run workflow**, elige `main` y `both`. Ejecuta primero con `publish` desactivado y revisa el artefacto `aur-recipes`. Cada push a `main` también prueba la publicación de ambas recetas en repositorios Git temporales. Comprueba que coincidan con el artefacto y que los reintentos eviten commits duplicados.
4. Activa `publish` en una ejecución manual para publicar ambas recetas. Puedes reintentar una sola variante. Si una ya está actualizada, se omite.
5. Para actualizar `-bin` automáticamente, define la variable **del repositorio** `AUR_PUBLISH=true` en **Settings → Secrets and variables → Actions → Variables**. La ejecución programada compara primero la versión y el SHA-256 del binario oficial con los publicados en AUR. Si coinciden, termina sin descargar los archivos del release ni generar la receta. Desactiva la variable para pausar el cron.

También puedes publicar desde tu equipo con `./packaging/aur/publish.sh both --publish`. Usa tu identidad Git y la clave cargada en `ssh-agent`. El script comprueba la [huella Ed25519 de AUR](https://aur.archlinux.org/) mediante el archivo `packaging/aur/known_hosts`.

## Verificación y mantenimiento

El workflow valida la versión, el SHA-256 de GitHub, el archivo `SHA256SUMS`, los bytes descargados y la estructura del tarball sin ejecutar binarios de upstream. El job de publicación regenera las recetas desde el mismo commit de este repositorio y vuelve a comprobar la versión y el hash. Solo envía los archivos de empaquetado a la rama `master` de cada repositorio de AUR. La integridad de una release nueva depende de la cuenta de upstream y de GitHub.

Si cambia el hash de una versión publicada o la versión retrocede, la publicación se detiene. Investiga el cambio en upstream. Para corregir una receta con el mismo `pkgver`, aumenta `pkgrel`. En `PKGBUILD.bin` coloca primero la versión y el hash de la release que quieres corregir. Las versiones posteriores vuelven a `pkgrel=1`. En `PKGBUILD.git`, actualiza la versión de referencia al modificar la receta. Los commits de desarrollo por sí solos se recogen al recompilar.

## Licencias

Las recetas, los scripts y el workflow se distribuyen bajo [0BSD](LICENSE), de acuerdo con la [guía de empaquetado de Arch](https://wiki.archlinux.org/title/Arch_package_guidelines#Licenses). La aplicación declara [MIT en su manifiesto](https://github.com/Gentleman-Programming/gentle-shell-gpui/blob/main/Cargo.toml). La versión v0.1.36 carece de un archivo de licencia en la raíz y en el tarball. Incluimos el [texto MIT con atribución al proyecto](packaging/aur/LICENSE.gpui) preparado para estos paquetes. Los nombres y logotipos se rigen por el [aviso de marcas de upstream](https://github.com/Gentleman-Programming/gentle-shell-gpui#license).
