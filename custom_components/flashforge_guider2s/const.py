DOMAIN = 'flashforge_guider2s'
CONF_PRINTERS = '3dprinters'
DEFAULT_PORT = 8899
CONF_SCAN_INTERVAL = 'scan_interval'
DEFAULT_SCAN_INTERVAL = 60
SERVICE_REFRESH = 'refresh'
SERVICE_PAUSE = 'pause'
SERVICE_RESUME = 'resume'
SERVICE_STOP = 'stop'
SERVICE_EMERGENCY_STOP = 'emergency_stop'
SERVICE_SET_NOZZLE_TEMP = 'set_nozzle_temperature'
SERVICE_SET_BED_TEMP = 'set_bed_temperature'
COMMANDS = {
    SERVICE_PAUSE: "M25",
    SERVICE_RESUME: "M24",
    SERVICE_STOP: "M0",
    SERVICE_EMERGENCY_STOP: "M112",
}
