# Turnix Compose

<p align="center">
  <a href="CHANGELOG.md"><img src="https://img.shields.io/github/v/tag/strigonix/turnix-compose?label=version" alt="Version"></a>
  <a href="https://github.com/strigonix/turnix-compose/actions/workflows/ci.yaml"><img src="https://github.com/strigonix/turnix-compose/actions/workflows/ci.yaml/badge.svg?event=pull_request" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-CC%20BY--NC--SA%204.0-176349" alt="Licencia CC BY-NC-SA 4.0"></a>
  <a href="https://turnix.codigojose.com"><img src="https://img.shields.io/badge/website-Turnix-176349" alt="Turnix"></a>
</p>


[Read in English](README.md)

Despliega Turnix, Turnix Admin y MariaDB con Docker Engine y Docker Compose.
Un servicio de migración aplica el esquema antes de que arranquen las
aplicaciones. Los ejemplos fijan las imágenes públicas en
`versions.env.example` y la serie estable de MariaDB en `13.1`.
Las futuras actualizaciones mayores de MariaDB se aplican de forma
manual tras revisar la migración y hacer una copia de seguridad.

## Elegir una release de Compose

Clona el repositorio una vez y fija el checkout al tag exacto que vayas
a desplegar. Para la primera release:

```sh
git clone https://github.com/strigonix/turnix-compose.git
cd turnix-compose
git switch --detach v0.5.0
```

## Preparar los archivos de entorno

Copia los ejemplos incluidos y mantén privados los archivos completados. Los repositorios de las aplicaciones documentan los ajustes opcionales.

```sh
cp .env.example .env
cp versions.env.example versions.env
cp .env.mariadb.example .env.mariadb
cp .env.turnix.example .env.turnix
cp .env.turnix-migrate.example .env.turnix-migrate
cp .env.turnix-admin.example .env.turnix-admin
chmod 600 .env .env.mariadb .env.turnix .env.turnix-migrate .env.turnix-admin versions.env
```

| Archivo | Qué configurar |
| --- | --- |
| `.env` y `versions.env` | Puertos publicados, volumen BOE si usas uno existente, y etiquetas de imagen. |
| `.env.mariadb` | Contraseña de root y nombre del esquema. |
| `.env.turnix` | `TURNIX_DB_HOST=db` y cuenta de ejecución sin permisos para modificar el esquema. Si vas a servir precios en la web, configura su token propietario. |
| `.env.turnix-migrate` | `TURNIX_DB_HOST=db` y usuario y contraseña de la cuenta migradora. |
| `.env.turnix-admin` | Cuenta de MariaDB y credenciales de la consola. Fija `TURNIX_ADMIN_DB_HOST=db`, `TURNIX_ADMIN_HOST=0.0.0.0` y `TURNIX_ADMIN_SECURE_COOKIE=true`. Mantén el puerto interno en 8010. |

Usa el mismo nombre de esquema en los cuatro archivos de servicio. Mantén
comentadas las rutas opcionales del frontal y el archivo BOE para usar las
de la imagen. Si un secreto contiene un dólar literal, una almohadilla o
espacios, ponlo entre comillas simples. Si usas una variable `_FILE`, monta
el archivo en la ruta indicada dentro del contenedor.

## Arranque normal

Con las cuentas de MariaDB ya preparadas, ejecuta desde Turnix Compose:

```sh
docker compose --env-file .env --env-file versions.env up -d
```

Compose espera a que MariaDB esté disponible. Después, `turnix-migrate`
usa la misma imagen seleccionada para Turnix y aplica las revisiones
pendientes de esquema y de datos BOE. Turnix y Admin esperan a que termine
con código cero. Si la migración falla, corrige el motivo que indiquen sus
logs y repite el mismo arranque.

```sh
docker compose --env-file .env --env-file versions.env logs turnix-migrate
```

### Primera instalación con una base vacía

1. Arranca MariaDB y entra con la cuenta propietaria. Crea las cuentas de
   ejecución y migración con sus respectivas contraseñas y
   [permisos](https://github.com/strigonix/turnix/blob/main/README.es.md#cuentas-de-base-de-datos-y-migraciones).

   ```sh
   docker compose --env-file .env --env-file versions.env up -d --wait db
   docker compose --env-file .env --env-file versions.env exec db mariadb -u root -p
   ```

2. Arranca Turnix. Su dependencia de migración instala el esquema y carga
   el archivo BOE automáticamente.

   ```sh
   docker compose --env-file .env --env-file versions.env up -d --wait turnix
   ```

3. Con las tablas ya creadas, prepara la cuenta y los
   [permisos de Turnix Admin](https://github.com/strigonix/turnix-admin/blob/main/README.es.md#permisos-de-mariadb).
   Ahora usa el arranque normal para levantar todo el conjunto.

Los puertos publicados escuchan en loopback. Accede a Admin mediante un
proxy HTTPS privado. El aprovisionamiento de las cuentas solo se hace una
vez. Conserva los volúmenes de MariaDB y el archivo BOE durante las
actualizaciones.

## Publicador opcional del histórico BOE

El publicador abre una PR firmada desde `migrations/*` a `development`
y la fusiona con squash al pasar los checks para las revisiones BOE
confirmadas. En el arranque normal queda deshabilitado. Para activarlo,
prepara una cuenta MariaDB de solo lectura, instala la App publicadora en
el repositorio Turnix de destino y guarda su clave PEM y la clave SSH de
firma en ficheros locales. Copia y completa su archivo de entorno:

```sh
cp .env.turnix-publisher.example .env.turnix-publisher
chmod 600 .env.turnix-publisher
```

En `.env`, apunta `TURNIX_PUBLISHER_APP_KEY` y
`TURNIX_PUBLISHER_SIGNING_KEY` a esas claves locales y descomenta:

```dotenv
COMPOSE_PROFILES=boe-publisher
```

Configura `TURNIX_PUBLISHER_LOGIN` con el login exacto del bot de la App.
El repositorio de destino tiene que reservar `migrations/*` para esa App.
El comando de arranque es el mismo en ambos modos:

```sh
docker compose --env-file .env --env-file versions.env up -d
```

Para desactivar un publicador que ya está en marcha, detén y elimina su
contenedor antes de quitar `COMPOSE_PROFILES=boe-publisher` del `.env`.

```sh
docker compose --env-file .env --env-file versions.env rm --stop --force turnix-boe-publisher
```

## Actualizar un despliegue existente

Para una **release de Compose**, descarga los tags y selecciona la versión
revisada. Sustituye `v0.5.0` por el tag que quieras aplicar. Conserva el
directorio del clon, los archivos de entorno configurados y los volúmenes.
Revisa el changelog y lleva a tus archivos locales los ajustes nuevos que
necesites de las plantillas.

```sh
git fetch --tags origin
git switch --detach v0.5.0
docker compose --env-file .env --env-file versions.env config --quiet
docker compose --env-file .env --env-file versions.env up -d --build
```

Para una **release de Turnix o Turnix Admin**, cambia la versión
correspondiente en `versions.env` y conserva el checkout de Compose en su
tag. El servicio de migración usa la imagen de Turnix seleccionada y aplica
las revisiones pendientes antes de arrancar las aplicaciones.

```sh
docker compose --env-file .env --env-file versions.env pull --ignore-buildable
docker compose --env-file .env --env-file versions.env up -d
```

## Desarrollo

Ejecuta `uvx --from pytest==9.2.0 pytest -q` para comprobar las reglas de
release, aprobación y validación de eventos. Con Docker en ejecución,
`python3 tests/smoke_release_stack.py` arranca un proyecto aislado,
aplica las migraciones y comprueba la disponibilidad de ambas aplicaciones.
Al salir elimina sus contenedores y volúmenes desechables.

## Despliegues solicitados por una release

El primer despliegue en producción es manual. El receptor acepta
`repository_dispatch` con tipo `turnix-release`, comprueba la App emisora
y exige los campos `repository`, `component` y `version`. Verifica el tag
de origen y deriva de él la referencia de la imagen.

Instala una App de GitHub dedicada al despacho con permiso **Contents: read
and write**, limitada a este repositorio. Pon el login exacto de su bot en
`TURNIX_DEPLOY_APP_LOGIN`. La App compartida de promociones es independiente.

Deja `TURNIX_DEPLOY_ENABLED` sin configurar hasta instalar y verificar el
desplegador coordinado. El workflow utiliza el entorno `production`,
restringido a `main`. Allí se configuran el host, usuario, puerto opcional,
clave privada y clave de host verificada con los secretos
`TURNIX_DEPLOY_*` de `deploy.yaml`. El comando SSH fijo
`turnix-deploy-request` recibe el JSON validado por la entrada estándar.

## Ramas y pull requests

- Abre las PR de `feature/**` a `development` y fusiónalas con squash.
- Ejecuta **Prepare release promotion** en `main`. La App
  `strigonix-releases` fecha el changelog y abre la PR de `release/<versión>`.
  Apruébala en GitHub y usa **Create a merge commit**. **Publish** valida el
  merge, crea el tag de Compose y usa la App para borrar la rama de release
  publicada. Puedes relanzarlo manualmente en `main` para reintentar el mismo
  commit.
- Abre los hotfixes críticos desde `hotfix/**` del propio repositorio hacia
  `main` y fusiónalos con squash. Si hace falta, lleva el cambio a
  `development` por una PR de feature.
- El propietario aprueba el SHA vigente de las PR ajenas. Sus propias PR
  reciben el check automáticamente. Fusiona desde GitHub con CI y CodeQL
  en verde.

## Licencia

[CC BY-NC-SA 4.0 Internacional](LICENSE).
