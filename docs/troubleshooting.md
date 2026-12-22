# Solución de problemas

## La aplicación no se actualiza

Actualiza con tu gestor de AUR. El actualizador interno intenta sustituir los ejecutables de `/usr/bin`, que administra Pacman. Si `-git` no detecta cambios de upstream, usa `--devel` al actualizar. Si cambiaste de gestor, registra los paquetes de desarrollo con `paru --gendb` o `yay --gendb`.

## La compilación de desarrollo tarda mucho

Para conservar el árbol de fuentes y los artefactos de Cargo con `paru`, usa `paru -S --keepsrc gentle-shell-gpui-git` en las compilaciones que quieras acelerar.

Para conservar los artefactos intermedios incluso cuando `makepkg` limpia el árbol de fuentes, usa una [caché de Cargo](https://doc.rust-lang.org/cargo/reference/build-cache.html) fuera de ese árbol. Reutiliza la misma ruta cada vez que reconstruyas el paquete.

```bash
env CARGO_BUILD_BUILD_DIR="$HOME/.cache/gentle-shell-gpui-build" paru -S gentle-shell-gpui-git
env CARGO_BUILD_BUILD_DIR="$HOME/.cache/gentle-shell-gpui-build" yay -S gentle-shell-gpui-git
```

La primera compilación llena la caché y tarda lo habitual. Las siguientes reutilizan los artefactos que sigan siendo válidos. La caché ocupa espacio en disco y se puede borrar para recuperar espacio o forzar una compilación desde cero.

## Problemas con el asistente o el vídeo

El asistente inicial comprueba Node.js, npm y Gentle Shell. Consulta la [guía de instalación de upstream](https://github.com/Gentleman-Programming/gentle-shell-gpui/blob/main/docs/install.md) para configurar los agentes.

Para fondos WebM instala `gst-plugins-good`. Para H.264 y HEVC añade `gst-libav`. Las recetas también indican dependencias opcionales para Git y XWayland.
