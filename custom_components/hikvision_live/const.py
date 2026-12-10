"""Constants for the Hikvision Live View integration."""

from homeassistant.const import Platform

DOMAIN = "hikvision_live"
MANUFACTURER = "Hikvision"

PLATFORMS: list[Platform] = [Platform.CAMERA]

CONF_CHANNELS = "channels"
CONF_STREAM = "stream"
CONF_RTSP_PORT = "rtsp_port"
CONF_USE_SSL = "use_ssl"

DEFAULT_PORT = 80
DEFAULT_RTSP_PORT = 554
DEFAULT_STREAM = "main"

STREAM_MAIN = "main"
STREAM_SUB = "sub"

ISAPI_DEVICE_INFO = "/ISAPI/System/deviceInfo"
ISAPI_STREAMING_CHANNELS = "/ISAPI/Streaming/channels"
ISAPI_PICTURE = "/ISAPI/Streaming/channels/{channel}/picture"
RTSP_PATH = "/Streaming/Channels/{channel}"

REQUEST_TIMEOUT = 15.0
