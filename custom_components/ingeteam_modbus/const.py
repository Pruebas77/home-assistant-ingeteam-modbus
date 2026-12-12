from typing import NamedTuple

DOMAIN = "ingeteam_modbus"
DEFAULT_NAME = "ingeteam"
DEFAULT_PORT = 502
DEFAULT_MODBUS_ADDRESS = 1
ATTR_MANUFACTURER = "Ingeteam"
ATTR_MODEL = "1Play TL M"
CONF_MODBUS_ADDRESS = "modbus_address"

# Socket timeout. It stays below the shortest block interval so a slow read
# never piles up behind the next one.
MODBUS_TIMEOUT = 2


class ModbusBlock(NamedTuple):
    """One Modbus read: a contiguous register range with its own cadence.

    The inverter chokes when asked for all 81 registers at once, so the read is
    split into small independent blocks. ``address`` is the zero based offset of
    the first input register (register 30001 + address) and ``count`` how many
    follow it.

    ``interval`` and ``offset`` are both in seconds. Every interval is a
    multiple of BLOCK_BASE_INTERVAL and every offset is a different whole second
    inside that window, which is what guarantees that two blocks are never read
    at the same instant: the phase difference is preserved forever, instead of
    drifting into collisions the way coprime intervals (3 s and 5 s, say)
    unavoidably would.

    ``primary`` marks the one block that decides availability. A failure of any
    other block only logs a warning and keeps the previous values, so a slow
    block going quiet does not take every entity down with it.
    """

    key: str
    address: int
    count: int
    interval: float
    offset: float
    primary: bool = False


# Base window. Every block interval has to be a multiple of it.
BLOCK_BASE_INTERVAL = 5

MODBUS_BLOCKS: tuple[ModbusBlock, ...] = (
    # 30038-30054: inverter AC power, power reduction, critical loads and the
    # internal meter. Availability is tied to this one.
    ModbusBlock("ac", 37, 17, 5, 0.0, primary=True),
    # 30070-30081: external meter (grid), extended BMS registers, total loads,
    # external PV and EV power.
    ModbusBlock("grid", 69, 12, 5, 1.0),
    # 30007-30012: lifetime counter, stop code and alarm code. Note that an
    # alarm therefore takes up to 90 s to show up; drop this to 30 s if an
    # automation has to react to it.
    ModbusBlock("life", 6, 6, 90, 2.0),
    # 30016-30037: inverter status, the whole battery block and both PV
    # strings. Status rides along for free, since it is contiguous.
    ModbusBlock("state", 15, 22, 5, 3.0),
    # 30055-30069: DC bus, temperatures, insulation, differential current,
    # digital inputs and outputs, BMS flags.
    ModbusBlock("diagnostics", 54, 15, 60, 4.0),
)

# Sensor tables. Every row is
#   [friendly name, data key, unit code, icon]
# and, optionally, a fifth element with the data key of the power sensor that has
# to be integrated to obtain this (energy) sensor.
#
# The unit code is translated into a real Home Assistant unit plus a device
# class by UNIT_MAP in sensor.py.

INVERTER_STATUS_TYPES = {
    "Stop_Event": ["Stop event code", "stop_code", None, None],
    "Alarms": ["Alarm code", "alarm_code", None, None],
    "Status": ["Status", "status", None, None],
    "Waiting_Time": ["Waiting Time to Connect to Grid", "waiting_time", "s", None],
    "Total_Operation_Time": ["Total Operation Time", "total_operation_time", "h", None],
}

INVERTER_SENSOR_TYPES = {
    "Active_Power": ["Active Power", "active_power", "W", None],
    "Active_Energy": ["Active Energy", "active_energy", "kWh", None, "active_power"],
    "Reactive_Power": ["Reactive Power", "reactive_power", "Var", None],
    "Power_factor": ["Power factor Cosφ", "power_factor", None, None],
    "Active_Power_Reduction_Ratio": ["Active Power Reduction Ratio", "ap_reduction_ratio", "%", None],
    "Active_Power_Reduction_Reason": ["Active Power Reduction Reason", "ap_reduction_reason", None, None],
    "Reactive_Power_Set-Point_Type": ["Reactive Power Set-Point Type", "reactive_setpoint_type", None, None],
    "CL_Voltage": ["Critical Loads Voltage", "cl_voltage", "V", None],
    "CL_Current": ["Critical Loads Current", "cl_current", "A", "mdi:current-ac"],
    "CL_Freq": ["Critical Loads Frequency", "cl_freq", "Hz", None],
    "CL_Active_Power": ["Critical Loads Active Power", "cl_active_power", "W", None],
    "CL_Active_Energy": ["Critical Loads Active Energy", "cl_active_energy", "kWh", None, "cl_active_power"],
    "CL_Reactive_Power": ["Critical Loads Reactive Power", "cl_reactive_power", "Var", None],
    "IM_Voltage": ["Internal Meter Voltage", "im_voltage", "V", None],
    "IM_Current": ["Internal Meter Current", "im_current", "A", "mdi:current-ac"],
    "IM_Freq": ["Internal Meter Frequency", "im_freq", "Hz", None],
    "IM_Active_Power": ["Internal Active Power", "im_active_power", "W", None],
    "IM_Active_Energy": ["Internal Active Energy", "im_active_energy", "kWh", None, "im_active_power"],
    "IM_Reactive_Power": ["Internal Reactive Power", "im_reactive_power", "Var", None],
    "IM_Power_Factor": ["Internal Power Factor Cosφ", "im_power_factor", None, None],
    "DC_Bus_Voltage": ["DC Bus Voltage", "dc_bus_voltage", "V", None],
    "Internal_Temperature": ["Internal Temperature", "temp_pcb", "C", None],
    "Positive_Isolation_Resistance": ["Positive Isolation Resistance", "positive_isolation_resistance", "kOhm", None],
    "Negative_Isolation_Resistance": ["Negative Isolation Resistance", "negative_isolation_resistance", "kOhm", None],
    "RMS_Differential_Current": ["RMS Differential Current", "rms_diff_current", "mA", "mdi:current-ac"],
    "DO_1_Status": ["Digital Output 1. Status", "do_1_status", None, None],
    "DO_2_Status": ["Digital Output 2. Status", "do_2_status", None, None],
    "DI_DRM0_Status": ["Digital Input DRM0 Status", "di_drm_status", None, None],
    "DI_2_Status": ["Digital Input 2. Status", "di_2_status", None, None],
    "DI_3_Status": ["Digital Input 3. Status", "di_3_status", None, None],
}

METER_SENSOR_TYPES = {
    "EM_Voltage": ["External Meter AC Voltage", "em_voltage", "V", "mdi:sine-wave"],
    "EM_Frequency": ["External Meter AC Frequency", "em_freq", "Hz", None],
    "EM_Grid_Power": ["External Meter AC Grid Power", "grid_power", "W", "mdi:transmission-tower"],
    "EM_Active_Power": ["External Meter AC Active Power", "em_active_power", "W", None],
    "EM_Active_Energy": ["External Meter AC Active Energy", "em_active_energy", "kWh", None, "em_active_power"],
    "EM_Active_Power_Returned": ["External Meter AC Active Power Returned", "em_active_power_returned", "W", None],
    "EM_Active_Energy_Returned": ["External Meter AC Active Energy Returned", "em_active_energy_returned", "kWh", None, "em_active_power_returned"],
    "EM_Reactive_Power": ["External Meter AC Reactive Power", "em_reactive_power", "Var", None],
}

PV_FIELD_SENSOR_TYPES = {
    "PV1_Voltage": ["PV1 Voltage", "pv1_voltage", "V", None],
    "PV1_Current": ["PV1 Current", "pv1_current", "A", "mdi:current-dc"],
    "PV1_Power": ["PV1 Power", "pv1_power", "W", None],
    "PV1_Energy": ["PV1 Energy", "pv1_energy", "kWh", None, "pv1_power"],
    "PV2_Voltage": ["PV2 Voltage", "pv2_voltage", "V", None],
    "PV2_Current": ["PV2 Current", "pv2_current", "A", "mdi:current-dc"],
    "PV2_Power": ["PV2 Power", "pv2_power", "W", None],
    "PV2_Energy": ["PV2 Energy", "pv2_energy", "kWh", None, "pv2_power"],
    "PV_External_Power": ["PV External Power", "external_pv_power", "W", None],
    "PV_External_Energy": ["PV External Energy", "external_pv_energy", "kWh", None, "external_pv_power"],
    "PV_Internal_Total_Power": ["PV Internal Total Power", "pv_internal_total_power", "W", None],
    "PV_Internal_Total_Energy": ["PV Internal Total Energy", "pv_internal_total_energy", "kWh", None, "pv_internal_total_power"],
    "PV_Total_Power": ["PV Total Power", "pv_total_power", "W", None],
    "PV_Total_Energy": ["PV Total Energy", "pv_total_energy", "kWh", None, "pv_total_power"],
    "Total_Loads_Power": ["Total Loads Power", "total_loads_power", "W", None],
    "Total_Loads_Energy": ["Total Loads Energy", "total_loads_energy", "kWh", None, "total_loads_power"],
    "EV_Power": ["EV Power", "ev_power", "W", None],
    "EV_Energy": ["EV Energy", "ev_energy", "kWh", None, "ev_power"],
}

BATTERY_SENSOR_TYPES = {
    "Battery_Voltage": ["Battery Voltage", "battery_voltage", "V", None],
    "Battery_Current": ["Battery Current", "battery_current", "A", "mdi:current-dc"],
    "Battery_Power": ["Battery Power", "battery_power", "W", "mdi:battery-charging"],
    "Battery_Charging_Power": ["Battery Charging Power", "battery_charging_power", "W", "mdi:battery-charging-100"],
    "Battery_Charging_Energy": ["Battery Charging Energy", "battery_charging_energy", "kWh", "mdi:battery-charging-100", "battery_charging_power"],
    "Battery_Discharging_Power": ["Battery Discharging Power", "battery_discharging_power", "W", "mdi:battery-charging-100"],
    "Battery_Discharging_Energy": ["Battery Discharging Energy", "battery_discharging_energy", "kWh", "mdi:battery-charging-100", "battery_discharging_power"],
    "Battery_SOC": ["Battery State of Charge", "battery_state_of_charge", "B", "mdi:battery-high"],
    "Battery_SOH": ["Battery State of Health", "battery_state_of_health", "%", None],
    "Battery_Charging_Voltage": ["Battery Charging Voltage", "battery_charging_voltage", "V", None],
    "Battery_Discharging_Voltage": ["Battery Discharging Voltage", "battery_discharging_voltage", "V", None],
    "Battery_Charging_Current_max": ["Battery Max. Charging Current", "battery_charging_current_max", "A", "mdi:current-dc"],
    "Battery_Discharging_Current_max": ["Battery Max. Discharging Current", "battery_discharging_current_max", "A", "mdi:current-dc"],
    "Battery_Status": ["Battery Status", "battery_status", None, None],
    "Battery_Temp": ["Battery Temp", "battery_temp", "C", None],
    "Battery_BMS_Alarm": ["Battery BMS Alarm", "battery_bms_alarm", None, None],
    "Battery_BMS_Alarms": ["Battery BMS Alarms", "battery_bms_alarms", None, None],
    "Battery_BMS_Flags": ["Battery BMS Flags", "battery_bms_flags", None, None],
    "Battery_BMS_Flags_Text": ["Battery BMS Flags Description", "battery_bms_flags_text", None, None],
    "Battery_BMS_Warnings": ["Battery BMS Warnings", "battery_bms_warnings", None, None],
    "Battery_BMS_Errors": ["Battery BMS Errors", "battery_bms_errors", None, None],
    "Battery_BMS_Faults": ["Battery BMS Faults", "battery_bms_faults", None, None],
    "Battery_BMS_Protections": ["Battery BMS Protections", "battery_bms_protections", None, None],
    "Battery_Charge_Limitation": ["Battery Charge Limitation Reason", "battery_charge_limitation_reason", None, None],
    "Battery_Discharch_Limitation": ["Battery Discharge Limitation Reason", "battery_discharge_limitation_reason", None, None],
    "Battery_Voltage_Internal": ["Battery Voltage Internal Sensor", "battery_voltage_internal", "V", None],
}

# Data keys that hold a monotonically increasing lifetime counter. They need
# TOTAL_INCREASING so that long term statistics record a sum, not a mean.
TOTAL_INCREASING_KEYS = frozenset({"total_operation_time"})

# Data keys whose value is a string. They must not get a numeric state class,
# otherwise Home Assistant logs an error on every single update.
TEXT_SENSOR_KEYS = frozenset(
    {
        "status",
        "battery_status",
        "battery_bms_alarms",
        "battery_bms_flags_text",
        "battery_bms_warnings",
        "battery_bms_errors",
        "battery_bms_faults",
        "battery_bms_protections",
        "reactive_setpoint_type",
        "battery_charge_limitation_reason",
        "battery_discharge_limitation_reason",
        "ap_reduction_reason",
        "do_1_status",
        "do_2_status",
        "di_drm_status",
        "di_2_status",
        "di_3_status",
    }
)

# Data keys of the values that describe the health of the device rather than
# what it is producing or consuming.
DIAGNOSTIC_KEYS = frozenset(
    {
        "positive_isolation_resistance",
        "negative_isolation_resistance",
        "dc_bus_voltage",
        "battery_bms_alarm",
        "battery_bms_alarms",
        "battery_bms_flags",
        "battery_bms_flags_text",
        "battery_bms_warnings",
        "battery_bms_errors",
        "battery_bms_faults",
        "battery_bms_protections",
        "do_1_status",
        "do_2_status",
        "di_drm_status",
        "di_2_status",
        "di_3_status",
    }
)

# Decimals shown by default, by unit code. They follow the resolution of the
# registers; DISPLAY_PRECISION_BY_KEY covers the ones that differ from their unit.
DISPLAY_PRECISION_BY_UNIT = {
    "A": 2,
    "mA": 1,
    "V": 1,
    "W": 0,
    "Var": 0,
    "Hz": 2,
    "C": 1,
    "B": 0,
    "%": 0,
    "kOhm": 0,
    "s": 0,
    "h": 0,
}

DISPLAY_PRECISION_BY_KEY = {
    "pv1_voltage": 0,
    "pv2_voltage": 0,
    "cl_voltage": 0,
    "im_voltage": 0,
    "em_voltage": 0,
    "dc_bus_voltage": 0,
    "em_freq": 1,
    "ap_reduction_ratio": 1,
    "power_factor": 3,
    "im_power_factor": 3,
}

# The tables below map register values to state keys, not to text: the text for
# each language lives in translations/, under the sensor's data key.
BOOLEAN_STATUS = {
    0: "Off",
    1: "On"
}

INVERTER_STATUS = {
    0: "stopped",
    1: "starting",
    2: "off_grid",
    3: "on_grid",
    4: "on_grid_standby_battery",
    5: "waiting_grid",
    6: "critical_loads_bypassed",
    7: "emergency_charge_pv",
    8: "emergency_charge_grid",
    9: "locked_waiting_reset",
    10: "error",
}

BATTERY_STATUS = {
    0: "standby",
    1: "discharging",
    2: "constant_current_charging",
    3: "constant_voltage_charging",
    4: "floating",
    5: "equalizing",
    6: "bms_communication_error",
    7: "not_configured",
    8: "capacity_calibration_1",
    9: "capacity_calibration_2",
    10: "standby_manual",
}

# Bit index -> alarm name. Register 30029 is a bit mask.
BATTERY_BMS_ALARMS = {
    0: "High Current Charge",
    1: "High Voltage",
    2: "Low Voltage",
    3: "High Temperature",
    4: "Low Temperature",
    5: "BMS Internal",
    6: "Cell Imbalance",
    7: "High Current Discharge",
    8: "System BMS Error",
}

# Bit index -> flag name. Register 30069 is a bit mask (note 10 of the
# register map, rev. _I added bit 4).
BATTERY_BMS_FLAGS = {
    0: "Stop Charge",
    1: "Stop Discharge",
    2: "Forced Charge (BMS)",
    3: "Calibration Needed",
    4: "Forced Charge (SOC)",
}

# Register 30043, note 8 of the register map.
REACTIVE_SETPOINT_TYPES = {
    0: "Cos(φ) Configuration",
    1: "Qac Communication",
    2: "Cos(φ) Communication",
    3: "Qac vs Vac Algorithm",
    4: "Cos(φ) vs Pac Algorithm",
}

BATTERY_LIMITATION_REASONS = {
    0: "none",
    1: "heat_sink_temperature",
    2: "pt100_temperature",
    3: "low_bus_voltage_protection",
    4: "battery_settings",
    5: "bms_communication",
    6: "soc_max",
    7: "soc_min",
    8: "max_battery_power",
    9: "modbus_command",
    10: "digital_input_2",
    11: "digital_input_3",
    12: "pv_charging_scheduling",
    13: "ems_strategy",
}

AP_REDUCTION_REASONS = {
    0: "none",
    1: "communication",
    2: "pcb_temperature",
    3: "heat_sink_temperature",
    4: "pac_vs_fac",
    5: "soft_start",
    6: "charge_power_configured",
    7: "pv_surplus_to_loads",
    8: "pac_vs_vac",
    9: "battery_power_limited",
    10: "grid_power_limited",
    11: "self_consumption",
    12: "high_bus_voltage_protection",
    13: "lvrt_hvrt",
    14: "nominal_ac_current",
    15: "grid_consumption_protection",
    16: "pv_surplus_to_grid",
}

# Data keys exposed as enum sensors -> the table with their possible states.
ENUM_SENSORS = {
    "status": INVERTER_STATUS,
    "battery_status": BATTERY_STATUS,
    "battery_charge_limitation_reason": BATTERY_LIMITATION_REASONS,
    "battery_discharge_limitation_reason": BATTERY_LIMITATION_REASONS,
    "ap_reduction_reason": AP_REDUCTION_REASONS,
}
