# Contribuir

Para cambios en las recetas o scripts, ejecuta las pruebas locales desde la raíz del repositorio. Los problemas de la aplicación se reportan en el [repositorio original](https://github.com/Gentleman-Programming/gentle-shell-gpui/issues).

## Probar localmente

Necesitas Bash, Python 3.11 o posterior, Git y curl. El script usa `makepkg` para generar los metadatos y `vercmp` al publicar. Si falta alguna de estas herramientas utiliza Docker con la imagen de Arch fijada en [arch-image](packaging/aur/arch-image). Ejecuta este comando desde la raíz del repositorio.

```bash
./packaging/aur/publish.sh both
```

Puedes sustituir `both` por `bin` o `git`. Revisa los directorios generados en `out/`. Para construir un paquete en Arch, instala `base-devel` y ejecuta `makepkg -s` como usuario normal desde el directorio correspondiente. La variante de desarrollo compila Rust en el equipo del usuario.

En Linux x86_64 puedes ejecutar las pruebas unitarias y simular una publicación con repositorios Git temporales. La simulación local usa recetas de prueba y requiere `vercmp` o Docker con la imagen de Arch. También comprueba que, si falla el segundo envío, el reintento solo publique la receta pendiente.

```bash
python3 -m unittest discover -s packaging/aur -v
./packaging/aur/test-publish.sh
```

## Integración continua

[CI](.github/workflows/ci.yml) se ejecuta en PR hacia `main` y en pushes a esa rama. Si el cambio solo afecta a la documentación, ejecuta la comprobación de Markdown. Para los demás cambios, ejecuta pruebas rápidas de empaquetado (pruebas unitarias, ShellCheck, actionlint y una prueba de publicación con repositorios temporales) y verificaciones en Arch en paralelo, sin compilar Rust.

En CI, la prueba de publicación vuelve a generar las recetas reales y las compara con las que preparó el workflow. En los pushes a `main` que afectan al empaquetado, el resumen también muestra las diferencias con AUR. Puedes hacer la misma comprobación en tu equipo con `./packaging/aur/publish.sh both --check`. Si alcanzas el límite de consultas anónimas, instala GitHub CLI y configura `GH_TOKEN` para autenticar las peticiones a la API.

El workflow valida la versión, el SHA-256 de GitHub, el archivo `SHA256SUMS`, la integridad de gzip, el contenido del tar y los segmentos ELF. Comprueba la licencia declarada en Cargo y exige revisión si los términos del archivo `LICENSE` de upstream difieren de la copia revisada en `LICENSE.gpui` o si aparece otro archivo de licencia en la raíz. Los cambios de espaciado, de año o de titular en las líneas de copyright se aceptan. Los archivos adicionales inofensivos del tar se muestran en el registro y no se instalan. Los enlaces, los duplicados, los archivos setuid o setgid y las rutas fuera de la carpeta de la release se rechazan. La integridad de una release nueva depende de la cuenta de upstream y de GitHub.

El CI comprueba las recetas en contenedores Arch limpios, sin credenciales de publicación. En los PR y en los pushes a `main` construye `-bin` y valida `-git` con `makepkg --nobuild`. Para `-git` comprueba la descarga y la preparación de las fuentes, valida el lanzador y verifica que el icono existe. En las ejecuciones manuales y el cron semanal se compila `-git` cuando está seleccionado. Los workflows usan el mismo commit de upstream para comprobar la licencia, preparar o compilar `-git` y volver a comprobar la licencia antes de publicar. La receta publicada sigue apuntando a `main`.

Al construir un paquete completo, el CI comprueba los dos ejecutables, valida el lanzador, decodifica el PNG y analiza el paquete con `namcap`. Los avisos quedan en el registro y los errores bloquean la publicación. El comando local `publish.sh` prepara las recetas sin ejecutar esta prueba de construcción.

Consulta la [guía de publicación](docs/publishing.md) para conocer los workflows de mantenimiento y los pasos para publicar.
