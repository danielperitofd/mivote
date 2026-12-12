#!/usr/bin/env bash
# Install as root:root mode 0750 at /usr/local/libexec/mivote-demo-admin.
# Never execute this copy from the application checkout as root.
set -euo pipefail
[[ $(id -u) == 0 && $# == 1 ]] || exit 2
[[ $0 == /usr/local/libexec/mivote-demo-admin && ! -L $0 ]] || exit 1
for directory in /usr /usr/local /usr/local/libexec /etc /etc/systemd /etc/systemd/system /var /var/lib; do
  [[ $(stat -c '%u' "$directory") == 0 ]] || exit 1
  permissions=$(stat -c '%a' "$directory")
  (( (8#$permissions & 8#022) == 0 )) || exit 1
done
marker_dir=/var/lib/mivote-demo-admin
[[ ! -L $marker_dir ]] || exit 1
maintenance=$marker_dir/maintenance
restore_marker=$marker_dir/restore-oid
install -d -o root -g root -m 0755 "$marker_dir"
unit_file_safe() {
  local unit=$1 path
  path=$(systemctl show -P FragmentPath "$unit")
  [[ $path == "/etc/systemd/system/$unit" && -f $path && ! -L $path ]] || exit 1
  [[ $(stat -c '%u' "$path") == 0 && $(stat -c '%a' "$path") =~ ^(600|640|644|700|740|744|750|754|755)$ ]] || exit 1
  [[ -z $(systemctl show -P DropInPaths "$unit") ]] || exit 1
}
for unit in mivote-demo-daphne.service mivote-demo-deadlines.service mivote-demo-deadlines.timer; do
  unit_file_safe "$unit"
done
[[ $(systemctl show -P User mivote-demo-daphne.service) == mivote-demo ]] || exit 1
[[ $(systemctl show -P User mivote-demo-deadlines.service) == mivote-demo ]] || exit 1
assert_stopped() {
  for unit in mivote-demo-daphne.service mivote-demo-deadlines.service mivote-demo-deadlines.timer; do
    if systemctl is-active --quiet "$unit"; then exit 1; fi
  done
}
case "$1" in
  enter)
    [[ ! -L $maintenance ]] || exit 1
    install -o root -g root -m 0644 /dev/null "$maintenance"
    ;;
  quiesce)
    [[ -f $maintenance ]] || exit 1
    systemctl stop mivote-demo-deadlines.timer
    systemctl stop mivote-demo-deadlines.service
    systemctl stop mivote-demo-daphne.service
    assert_stopped
    ;;
  assert-quiesced)
    [[ -f $maintenance ]] || exit 1
    assert_stopped
    ;;
  exit)
    rm -f -- "$maintenance"
    ;;
  restart)
    [[ -f $maintenance ]] || exit 1
    systemctl restart mivote-demo-daphne.service
    systemctl restart mivote-demo-deadlines.timer
    ;;
  restore-create)
    [[ -f $maintenance && ! -e $restore_marker && ! -L $restore_marker ]] || exit 1
    attributes=$(runuser -u postgres -- psql -X -At -d postgres -c "SELECT rolcanlogin,rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls FROM pg_roles WHERE rolname='mivote_demo_restore_user'")
    [[ $attributes == 't|f|f|f|f|f' ]] || exit 1
    runuser -u postgres -- createdb --owner=mivote_demo_restore_user mivote_demo_restore_test
    runuser -u postgres -- psql -X -v ON_ERROR_STOP=1 -d postgres -c 'REVOKE ALL ON DATABASE mivote_demo_restore_test FROM PUBLIC'
    oid=$(runuser -u postgres -- psql -X -At -d postgres -c "SELECT oid FROM pg_database WHERE datname='mivote_demo_restore_test' AND datdba='mivote_demo_restore_user'::regrole")
    [[ $oid =~ ^[0-9]+$ ]] || exit 1
    printf '%s\n' "$oid" > "$restore_marker"
    chmod 0600 "$restore_marker"
    ;;
  restore-drop)
    [[ -f $maintenance && -f $restore_marker && ! -L $restore_marker && $(stat -c '%u:%a' "$restore_marker") == 0:600 ]] || exit 1
    read -r expected < "$restore_marker"
    [[ $expected =~ ^[0-9]+$ ]] || exit 1
    actual=$(runuser -u postgres -- psql -X -At -d postgres -c "SELECT oid FROM pg_database WHERE datname='mivote_demo_restore_test' AND datdba='mivote_demo_restore_user'::regrole")
    [[ $actual == "$expected" ]] || exit 1
    runuser -u postgres -- dropdb mivote_demo_restore_test
    rm -f -- "$restore_marker"
    ;;
  *) exit 2 ;;
esac
