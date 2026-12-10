#!/usr/bin/env bash
# Clave de root de MariaDB: verificar, mostrar o restablecer.
#
# Corre desde la carpeta del despliegue (donde están el compose y el .env); no
# necesita el repo: se puede bajar solo con curl. Usa el compose que `docker
# compose` encuentre ahí (COMPOSE_FILE si está definido).
#
#   bash db_root_password.sh verificar
#   bash db_root_password.sh mostrar
#   bash db_root_password.sh cambiar [--password CLAVE] [--app-lan] [--sin-respaldo] [--yes]
#
# La clave REAL de root no se puede leer: MariaDB guarda solo un hash.
#   verificar  compara .env, el entorno del contenedor y el login real de root
#              (no imprime claves).
#   mostrar    imprime lo que creen .env y el contenedor (puede no ser la real;
#              `verificar` dice si lo es).
#   cambiar    la restablece: respalda, detiene el stack, arranca MariaDB sin
#              chequeo de claves (--skip-grant-tables --skip-networking, sin
#              acceso por red), cambia todas las filas root, actualiza .env,
#              levanta de nuevo y verifica. Con --app-lan, además pasa
#              <DB_USER>@localhost a <DB_USER>@% (acceso desde la LAN).
#              Sin --password genera una clave hex de 48 caracteres.
set -euo pipefail

ENV_FILE=".env"
RECOVERY="db-recover"

fallar() { echo "[root-pw] ERROR: $*" >&2; exit 1; }
info() { echo "[root-pw] $*"; }
dc() { docker compose "$@"; }
# exec sin stdin: `compose exec -T` hereda el del script y se traga lo que se escriba
# (la confirmación de `cambiar` leía EOF).
dce() { docker compose exec -T "$@" </dev/null; }

[ -f "$ENV_FILE" ] || fallar "no hay $ENV_FILE aquí: ejecute desde la carpeta del despliegue"
command -v docker >/dev/null || fallar "falta docker"

# Lee una clave de .env SIN ejecutarlo (source ejecutaría lo que haya en el archivo).
valor_env() {
    local v
    v="$(grep -E "^$1=" "$ENV_FILE" | tail -n1 | cut -d= -f2-)" || true
    v="${v%\"}"; v="${v#\"}"; v="${v%\'}"; v="${v#\'}"
    printf '%s' "$v"
}

db_en_ejecucion() { [ -n "$(dc ps --status running -q db 2>/dev/null)" ]; }
clave_del_contenedor() { dce db printenv MYSQL_ROOT_PASSWORD; }

# Login real de root con la clave del entorno del contenedor.
root_funciona_con_contenedor() {
    dce db sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mariadb -uroot -e "select 1"' >/dev/null 2>&1
}

# Login real de root con la clave de .env (pasa por el entorno, nunca por argv).
root_funciona_con_env() {
    MYSQL_PWD="$(valor_env DB_ROOT_PASSWORD)" \
        dce -e MYSQL_PWD db mariadb -uroot -e "select 1" >/dev/null 2>&1
}

cmd_verificar() {
    db_en_ejecucion || fallar "el servicio db no está en ejecución (docker compose up -d db)"
    local en_env en_cont ok=0
    en_env="$(valor_env DB_ROOT_PASSWORD)"
    [ -n "$en_env" ] || fallar "DB_ROOT_PASSWORD no está en $ENV_FILE"
    en_cont="$(clave_del_contenedor)"

    if [ "$en_env" = "$en_cont" ]; then
        info ".env == entorno del contenedor: IGUAL"
    else
        info ".env vs entorno del contenedor: DISTINTO (el contenedor nació con otra clave;"
        info "   'docker compose up -d' lo recrea con la de .env)"
    fi
    if root_funciona_con_env; then
        info "login real de root con la clave de .env: OK"
    else
        info "login real de root con la clave de .env: FALLA"; ok=1
    fi
    if root_funciona_con_contenedor; then
        info "login real de root con la clave del contenedor: OK"
    else
        info "login real de root con la clave del contenedor: FALLA"; ok=1
    fi
    [ "$ok" = 0 ] || info "Para restablecerla: bash $0 cambiar"
    return "$ok"
}

cmd_mostrar() {
    echo "AVISO: esto es lo que CREEN .env y el contenedor, no necesariamente la clave real"
    echo "       (MariaDB solo guarda un hash). 'verificar' dice si funciona."
    echo
    echo "DB_ROOT_PASSWORD en $ENV_FILE:      $(valor_env DB_ROOT_PASSWORD)"
    if db_en_ejecucion; then
        echo "MYSQL_ROOT_PASSWORD del contenedor: $(clave_del_contenedor)"
    else
        echo "MYSQL_ROOT_PASSWORD del contenedor: (db no está en ejecución)"
    fi
}

generar_clave() {
    if command -v openssl >/dev/null; then
        openssl rand -hex 24
    else
        head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n'
    fi
}

DETENIDO=0
terminar() {
    local codigo=$?
    docker rm -f "$RECOVERY" >/dev/null 2>&1 || true
    if [ "$DETENIDO" = 1 ]; then
        info "Algo falló: levantando el stack de nuevo…"
        dc up -d >/dev/null 2>&1 || echo "[root-pw] NO se pudo levantar: ejecute 'docker compose up -d'" >&2
    fi
    exit "$codigo"
}

cmd_cambiar() {
    local nueva="" app_lan=0 sin_respaldo=0 yes=0
    while [ $# -gt 0 ]; do
        case "$1" in
            --password) [ $# -ge 2 ] || fallar "--password pide un valor"; nueva="$2"; shift 2 ;;
            --app-lan) app_lan=1; shift ;;
            --sin-respaldo) sin_respaldo=1; shift ;;
            --yes) yes=1; shift ;;
            *) fallar "opción desconocida: $1" ;;
        esac
    done
    [ -n "$nueva" ] || nueva="$(generar_clave)"
    # Conjunto restringido a propósito: va a .env (sed) y a SQL sin escapes.
    [[ "$nueva" =~ ^[A-Za-z0-9._-]{16,}$ ]] \
        || fallar "la clave debe tener 16+ caracteres de [A-Za-z0-9._-] (sin \$ # comillas ni espacios)"

    # 1) Respaldo con el usuario de la app (root no sirve: es lo que se arregla).
    if [ "$sin_respaldo" = 0 ]; then
        db_en_ejecucion || fallar "db no está en ejecución: levántela para respaldar, o use --sin-respaldo"
        local archivo; archivo="respaldo_pre_root_$(date +%Y%m%d_%H%M%S).sql.gz"
        info "Respaldando a $archivo …"
        dce db sh -c 'export MYSQL_PWD="$MYSQL_PASSWORD"
            exec mariadb-dump --single-transaction --quick --add-drop-table --no-tablespaces \
              --skip-lock-tables --hex-blob --default-character-set=utf8mb4 \
              -u"$MYSQL_USER" "$MYSQL_DATABASE"' | gzip > "$archivo" \
            || { rm -f "$archivo"; fallar "el respaldo falló: no se tocó nada"; }
        # mariadb-dump cierra con «-- Dump completed»: sin esa línea el volcado quedó a medias
        # (el tamaño no sirve de criterio: una base chica comprime a menos de 1 KB).
        gzip -t "$archivo" && zcat "$archivo" | tail -n 3 | grep -q 'Dump completed' \
            || { rm -f "$archivo"; fallar "el respaldo salió incompleto o corrupto: no se tocó nada"; }
    fi

    # 2) Confirmación.
    if [ "$yes" = 0 ]; then
        echo "Se detendrá TODO el stack (la app queda caída unos minutos) y se cambiará la clave de root."
        read -r -p "Escriba CAMBIAR para continuar: " resp || resp=""
        [ "$resp" = "CAMBIAR" ] || fallar "cancelado: no se tocó nada"
    fi

    trap terminar EXIT
    # 3) Detener todo: dos mariadbd sobre el mismo datadir lo corrompen.
    info "Deteniendo el stack…"
    DETENIDO=1
    dc stop >/dev/null
    ! db_en_ejecucion || fallar "db sigue en ejecución; no se continúa"

    # 4) MariaDB de recuperación: sin chequeo de claves y sin red.
    info "Arrancando MariaDB de recuperación (sin acceso por red)…"
    dc run --no-deps -d --name "$RECOVERY" db mariadbd --skip-grant-tables --skip-networking >/dev/null
    local i
    for i in $(seq 1 60); do
        docker exec "$RECOVERY" mariadb-admin ping >/dev/null 2>&1 && break
        [ "$i" = 60 ] && fallar "MariaDB de recuperación no arrancó en 60 s"
        sleep 1
    done

    # 5) Cambiar todas las filas root (FLUSH primero: con grants apagados ALTER USER falla).
    local hosts h sql="FLUSH PRIVILEGES;"
    hosts="$(docker exec "$RECOVERY" mariadb -uroot -N -e "SELECT Host FROM mysql.user WHERE User='root'")"
    [ -n "$hosts" ] || fallar "no hay filas root en mysql.user"
    while IFS= read -r h; do
        sql+=" ALTER USER 'root'@'$h' IDENTIFIED BY '$nueva';"
        info "root@$h → nueva clave"
    done <<< "$hosts"

    if [ "$app_lan" = 1 ]; then
        local app; app="$(valor_env DB_USER)"; app="${app:-folios_app}"
        local n_local n_pct
        n_local="$(docker exec "$RECOVERY" mariadb -uroot -N -e "SELECT COUNT(*) FROM mysql.user WHERE User='$app' AND Host='localhost'")"
        n_pct="$(docker exec "$RECOVERY" mariadb -uroot -N -e "SELECT COUNT(*) FROM mysql.user WHERE User='$app' AND Host='%'")"
        if [ "$n_local" = 1 ] && [ "$n_pct" = 0 ]; then
            sql+=" RENAME USER '$app'@'localhost' TO '$app'@'%';"
            info "$app@localhost → $app@%"
        else
            info "$app: nada que renombrar (localhost=$n_local, %=$n_pct)"
        fi
    fi
    sql+=" FLUSH PRIVILEGES;"
    docker exec -i "$RECOVERY" mariadb -uroot <<< "$sql"

    # 6) .env (con copia) ANTES de limpiar: si algo falla después, ya coincide con la base.
    local copia; copia="$ENV_FILE.bak.$(date +%Y%m%d_%H%M%S)"
    cp -p "$ENV_FILE" "$copia"
    chmod 600 "$copia"   # trae la clave vieja
    [ "$(stat -c %a "$ENV_FILE")" = "600" ] \
        || info "AVISO: $ENV_FILE tiene permisos $(stat -c %a "$ENV_FILE") y guarda claves: chmod 600 $ENV_FILE"
    if grep -qE '^DB_ROOT_PASSWORD=' "$ENV_FILE"; then
        sed -i "s|^DB_ROOT_PASSWORD=.*|DB_ROOT_PASSWORD=$nueva|" "$ENV_FILE"
    else
        printf 'DB_ROOT_PASSWORD=%s\n' "$nueva" >> "$ENV_FILE"
    fi
    info ".env actualizado (copia del anterior: $copia — contiene la clave vieja, bórrela luego)"

    # 7) Limpiar y levantar (compose recrea db: su MYSQL_ROOT_PASSWORD cambió).
    docker rm -f "$RECOVERY" >/dev/null
    DETENIDO=0
    info "Levantando el stack…"
    dc up -d >/dev/null

    # 8) Verificar de verdad.
    for i in $(seq 1 90); do
        root_funciona_con_contenedor && break
        [ "$i" = 90 ] && fallar "root no entra tras levantar: .env quedó con la clave nueva; copia vieja en $copia"
        sleep 1
    done
    dce db sh -c 'MYSQL_PWD="$MYSQL_PASSWORD" mariadb -u"$MYSQL_USER" "$MYSQL_DATABASE" -e "select 1"' >/dev/null \
        || fallar "el usuario de la app ya no entra (no debía cambiar): revise antes de seguir"
    trap - EXIT

    info "LISTO. root entra con la clave nueva y el usuario de la app sigue funcionando."
    echo
    echo "Nueva clave de root (también en $ENV_FILE): $nueva"
}

case "${1:-}" in
    verificar) cmd_verificar ;;
    mostrar) cmd_mostrar ;;
    cambiar) shift; cmd_cambiar "$@" ;;
    *) sed -n '2,23p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
