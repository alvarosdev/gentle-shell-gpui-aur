<div align="center">

# Gentle Shell GPUI para AUR

![Proyecto no oficial](https://img.shields.io/badge/proyecto-NO_OFICIAL-E5484D?style=for-the-badge)
[![Arch Linux x86_64](https://img.shields.io/badge/Arch_Linux-x86__64-1793D1?style=for-the-badge&logo=archlinux&logoColor=white)](https://archlinux.org/)
[![Autor original: Gentleman Programming](https://img.shields.io/badge/autor_original-Gentleman_Programming-F095C8?style=for-the-badge&logo=github&logoColor=white)](https://github.com/Gentleman-Programming)

[![CI](https://github.com/alvarosdev/gentle-shell-gpui-aur/actions/workflows/ci.yml/badge.svg)](https://github.com/alvarosdev/gentle-shell-gpui-aur/actions/workflows/ci.yml)
[![AUR bin](https://img.shields.io/aur/version/gentle-shell-gpui-bin?style=for-the-badge&logo=archlinux&logoColor=white&label=AUR%20bin&color=3FB950)](https://aur.archlinux.org/packages/gentle-shell-gpui-bin)
[![AUR git](https://img.shields.io/aur/version/gentle-shell-gpui-git?style=for-the-badge&logo=git&logoColor=white&label=AUR%20git&color=F78166)](https://aur.archlinux.org/packages/gentle-shell-gpui-git)

</div>

> [!CAUTION]
> **Este es un proyecto comunitario y NO oficial.** No tiene relación directa con [Gentleman Programming](https://github.com/Gentleman-Programming), ni está afiliado, patrocinado o respaldado por su autor.

Recetas comunitarias para instalar [Gentle Shell GPUI](https://github.com/Gentleman-Programming/gentle-shell-gpui) en Arch Linux x86_64. Ambas incluyen la aplicación, el servidor, el lanzador de escritorio y el icono. Elige una de las dos porque instalan los mismos ejecutables.

## Instalación

Ejecuta el comando del gestor de AUR que uses.

| Paquete | paru | yay |
| --- | --- | --- |
| Estable, con los binarios de la última release | `paru -S gentle-shell-gpui-bin` | `yay -S gentle-shell-gpui-bin` |
| Desarrollo, compilado desde la rama `main` de upstream | `paru -S gentle-shell-gpui-git` | `yay -S gentle-shell-gpui-git` |

## Actualización

Para actualizar la versión estable, usa `paru -Syu` o `yay -Syu`.

Los gestores de AUR detectan las nuevas versiones de `-bin` y las revisiones del empaquetado comparando la versión instalada con la publicada en AUR. Para que también comprueben si avanzó `main` de upstream para `-git`, actualiza con el comando del gestor que uses.

```bash
paru -Syu --devel
yay -Syu --devel
```

Con `--devel`, el gestor compara el commit remoto con el que registró al instalar el paquete. Cuando reconstruye `-git`, `pkgver()` calcula la versión a partir del commit descargado. Si migraste de gestor y tus paquetes de desarrollo aún no están registrados, puedes inicializar el seguimiento con `paru --gendb` o `yay --gendb`.

## Uso del paquete instalado

Actualiza la aplicación con tu gestor de AUR. El actualizador interno intenta sustituir los ejecutables de `/usr/bin`, que administra Pacman. Al iniciar la aplicación por primera vez, el asistente comprueba Node.js, npm y Gentle Shell. Consulta la [guía de instalación de upstream](https://github.com/Gentleman-Programming/gentle-shell-gpui/blob/main/docs/install.md) para configurar los agentes.

Los paquetes indican dependencias opcionales para la integración con Git, XWayland y los códecs de vídeo. Para fondos WebM instala `gst-plugins-good`. Para H.264 y HEVC añade `gst-libav`.

## Documentación

- [Contribuir y verificar paquetes](CONTRIBUTING.md)
- [Resolver problemas y acelerar compilaciones](docs/troubleshooting.md)
- [Publicar y mantener los paquetes en AUR](docs/publishing.md)

## Créditos

**Todo el crédito de la aplicación es de [Gentleman Programming](https://github.com/Gentleman-Programming)** (Alan Buscaglia), su autor original.

- 🖥️ [gentle-shell-gpui](https://github.com/Gentleman-Programming/gentle-shell-gpui): la app de escritorio que se empaqueta aquí
- 🐚 [gentle-shell](https://github.com/Gentleman-Programming/gentle-shell): Gentle Shell, la herramienta sobre la que funciona la app

Los nombres, marcas y logotipos pertenecen a su autor. Ver [TRADEMARKS.md](https://github.com/Gentleman-Programming/gentle-shell/blob/main/TRADEMARKS.md).

> [!TIP]
> ¿Encontraste un error? Si es de la **instalación o el paquete**, repórtalo [en este repo](https://github.com/alvarosdev/gentle-shell-gpui-aur/issues). Si es de la **app**, repórtalo en el [repo original](https://github.com/Gentleman-Programming/gentle-shell-gpui/issues). Y si te gusta, ⭐ déjale una estrella al [proyecto original](https://github.com/Gentleman-Programming/gentle-shell-gpui).

## Licencias

Las recetas, los scripts y los workflows se distribuyen bajo [0BSD](LICENSE), de acuerdo con la [guía de empaquetado de Arch](https://wiki.archlinux.org/title/Arch_package_guidelines#Licenses). La aplicación declara [MIT en su manifiesto](https://github.com/Gentleman-Programming/gentle-shell-gpui/blob/main/Cargo.toml). El tarball de las releases no incluye el archivo de licencia, por lo que las recetas lo aportan por separado. `-bin` instala el `LICENSE` exacto del tag de la release, o la [copia revisada](packaging/aur/LICENSE.gpui) si el tag no lo incluye. `-git` instala la copia revisada y, si existe, el `LICENSE` del commit compilado como `LICENSE.upstream`. Los nombres y logotipos se rigen por el [aviso de marcas de upstream](https://github.com/Gentleman-Programming/gentle-shell-gpui#license).
