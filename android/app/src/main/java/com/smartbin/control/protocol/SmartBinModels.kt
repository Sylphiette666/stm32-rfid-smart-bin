package com.smartbin.control.protocol

enum class ConnectionState(val label: String) {
    DISCONNECTED("未连接"),
    CONNECTING("连接中..."),
    CONNECTED("已连接"),
    DEMO("模拟演示")
}

enum class OperatingMode(val wireName: String, val label: String, val subtitle: String) {
    DEPOSIT("DEPOSIT", "投放模式", "刷卡后伸手开盖计分"),
    QUERY("QUERY", "查询模式", "刷卡查分 / 兑换准备"),
    MANUAL("MANUAL", "遥控模式", "蓝牙持续按键遥控行驶"),
    LINE("LINE", "自动循迹", "巡黑线至 1/2 号回收站"),
    CONVENIENCE("CONVENIENCE", "便捷开盖", "伸手靠近自动开盖不计分"),
    MAINTENANCE("MAINTENANCE", "维护清桶", "需管理员授权，满桶可开盖");

    companion object {
        fun fromWire(value: String): OperatingMode =
            entries.firstOrNull { it.wireName.equals(value, ignoreCase = true) } ?: DEPOSIT
    }
}

enum class LidState(val code: Int, val label: String) {
    IDLE(0, "已闭合"),
    OPENING(1, "开盖中"),
    WAIT(2, "已打开/等待"),
    BLOCK(3, "检测入桶"),
    COMMIT(4, "写入积分"),
    DELAY(5, "延时关盖"),
    CLOSING(6, "关盖中"),
    HELD(7, "暂停保持");

    companion object {
        fun fromCode(code: Int): LidState = entries.firstOrNull { it.code == code } ?: IDLE
    }
}

enum class HoldReason(val code: Int, val label: String) {
    NONE(0, "无"),
    BEAM(1, "投递口光束遮挡"),
    FAULT(2, "安全故障触发"),
    STORAGE(3, "外部存储异常"),
    SERVO(4, "舵机标定调试中");

    companion object {
        fun fromCode(code: Int): HoldReason = entries.firstOrNull { it.code == code } ?: NONE
    }
}

enum class StoreState(val code: Int, val label: String) {
    LOADING(0, "加载中"),
    FRESH(1, "全新未初始化"),
    READY(2, "正常就绪"),
    BUSY(3, "写入繁忙"),
    CORRUPT(4, "账本损坏保护"),
    OFFLINE(5, "FLASH 离线");

    companion object {
        fun fromCode(code: Int): StoreState = entries.firstOrNull { it.code == code } ?: OFFLINE
    }
}

enum class LightMode(val code: Int, val label: String, val wireCmd: String) {
    AUTO(0, "自动光控", "AUTO"),
    MANUAL_ON(1, "手动常开", "ON"),
    MANUAL_OFF(2, "手动常关", "OFF");

    companion object {
        fun fromCode(code: Int): LightMode = entries.firstOrNull { it.code == code } ?: AUTO
    }
}

enum class FullState(val wireName: String, val label: String) {
    NO("NO", "未满"),
    YES("YES", "已满"),
    UNKNOWN("UNKNOWN", "未知");

    companion object {
        fun fromWire(value: String): FullState =
            entries.firstOrNull { it.wireName.equals(value, ignoreCase = true) } ?: UNKNOWN
    }
}

enum class FaultBit(val bit: Int, val label: String, val hint: String, val critical: Boolean) {
    ESTOP(0, "急停开关触发 (PB13)", "旋开红色急停蘑菇头后点击「清锁」", true),
    COLLISION(1, "前部碰撞横杠 (PB12)", "移开前部障碍确认双微动回弹后「清锁」", true),
    TILT(2, "机身倾角过大 (>18°)", "将车体放平 (<10°) 后「清锁」", true),
    BATTERY(3, "电池电压过低", "充电至 ≥7.0 V 后「清锁」", true),
    LID(4, "桶盖开合异常", "检查舵机/桶盖及光束，再「清锁」或「关盖」", false),
    MCP(5, "MCP23017 扩展离线", "检查 I2C 线束与 3.3V 供电", true),
    MPU(6, "MPU6050 姿态离线", "检查 I2C 线束与模块供电", false),
    OBSTACLE(7, "前方避障触发 (PB8)", "移开前方障碍物后「清锁」", false),
    LINE(8, "循迹脱线停车", "将循迹探头对准黑线后「清锁」", false),
    STOP(9, "人工停车锁存", "确认安全后点击「清锁 CLEAR」恢复", false),
    COMMAND(10, "遥控/串口通信超时", "持续遥控需 300ms 内保活，点「清锁」恢复", false),
    CLOCK(11, "外部晶振时钟故障", "检查 8MHz HSE 晶振并复位主板", true),
    SCHED(12, "主循环调度超时", "检查任务阻塞情况后「清锁」", false),
    ADC(13, "电池电压 ADC 异常", "检查分压电阻及 ADC 采样", true);

    companion object {
        fun decode(mask: Long): List<FaultBit> =
            entries.filter { (mask and (1L shl it.bit)) != 0L }
    }
}

enum class UserRole(val code: Int, val label: String, val wireName: String) {
    USER(0, "普通用户", "USER"),
    ADMIN(1, "管理员", "ADMIN");

    companion object {
        fun fromCode(code: Int): UserRole = if (code == 1) ADMIN else USER
    }
}

enum class UserStatus(val code: Int, val label: String) {
    ACTIVE(1, "正常"),
    LOST(2, "挂失"),
    DELETED(3, "注销");

    companion object {
        fun fromCode(code: Int): UserStatus = entries.firstOrNull { it.code == code } ?: ACTIVE
    }
}

enum class TxType(val code: Int, val label: String) {
    REGISTER(1, "注册"),
    STATUS(2, "状态变更"),
    DEPOSIT(3, "投放加分"),
    REDEEM(4, "积分兑换"),
    CONFIG(5, "参数配置"),
    BOOT(6, "系统开机"),
    ADMIN_RECOVER(7, "管理员恢复"),
    ROLE(8, "角色变更");

    companion object {
        fun fromCode(code: Int): TxType? = entries.firstOrNull { it.code == code }
    }
}

data class StatusTelemetry(
    val mode: OperatingMode = OperatingMode.DEPOSIT,
    val faultMask: Long = 0L,
    val armed: Boolean = false,
    val lidState: LidState = LidState.IDLE,
    val vbatMv: Int = 0,
    val seq: Long = 0L,
    val storeState: StoreState = StoreState.OFFLINE,
    val mcpOnline: Boolean = false,
    val mpuOnline: Boolean = false,
    val rfidOnline: Boolean = false,
    val norJedec: String = "000000",
    val oledOnline: Boolean = false,
    val fullState: FullState = FullState.UNKNOWN,
    val rangeMm: Int = 0,
    val loopMaxMs: Long = 0L,
    val updatedAtMs: Long = 0L
) {
    val activeFaults: List<FaultBit> get() = FaultBit.decode(faultMask)
    val batteryVolts: Float get() = vbatMv / 1000f
    /** 2S Li-ion practical display estimate: 6.6 V (0%) .. 8.4 V (100%). */
    val batteryPercent: Int
        get() = if (vbatMv <= 0) 0 else (((vbatMv - 6600f) / (8400f - 6600f)) * 100f).toInt().coerceIn(0, 100)
}

enum class SensorId(val bit: Int, val label: String, val desc: String) {
    RANGE(0, "满桶超声波 (HC-SR04)", "关闭后停止桶内测距，不触发满桶锁停"),
    BEAM(1, "投递口 F3 对射 (PA12)", "关闭后忽略光束遮挡，不暂停关盖也不计分"),
    DHT(2, "DHT11 温湿度 (PB11)", "关闭后停止单总线温湿度采样"),
    LIGHT(3, "光敏自动控灯 (PB0)", "关闭后停用自动光控（仍可手动开关白灯）"),
    NEAR(4, "顶部靠近红外 (GPB3)", "关闭后忽略挥手靠近感应，不自动开盖"),
    COLL(5, "碰撞横杠微动 (PB12)", "关闭后忽略前部碰撞锁停（急停 PB13 仍强制生效）"),
    OBS(6, "前方避障红外 (PB8)", "关闭后忽略前方避障停车（C1 默认关闭待接上拉）"),
    MPU(7, "MPU6050 姿态倾角", "关闭后停止姿态采样与 ≥18° 倾倒锁停"),
    RFID(8, "RC522 刷卡读卡器", "关闭后暂停刷卡轮询，重新打开立即恢复"),
    LINE(9, "三路红外循迹探头", "关闭后停用循迹检测与自动循迹行驶");

    fun isEnabled(sensorOffMask: Int): Boolean = (sensorOffMask and (1 shl bit)) == 0
}

data class ConfigTelemetry(
    val closeUs: Int = 1500,
    val openUs: Int = 1500,
    val fullMm: Int = 65,
    val clearMm: Int = 85,
    val pwmMax: Int = 25,
    val lightOn: Int = 2700,
    val lightOff: Int = 2000,
    val adcScale: Int = 1000,
    val rollZero: Int = 0,
    val pitchZero: Int = 0,
    val calibrated: Boolean = false,
    val mute: Boolean = false,
    val volume: Int = 100,
    val lightMode: LightMode = LightMode.AUTO,
    val lightOnNow: Boolean = false,
    val adminSecondsLeft: Int = 0,
    val pendingSecondsLeft: Int = 0,
    val pendingTxType: TxType? = null,
    val registerWaiting: Boolean = false,
    val holdReason: HoldReason = HoldReason.NONE,
    val depositArmedUserId: Int = 0,
    val servoPulseUs: Int = 0,
    val lineStationsPassed: Int = 0,
    val lineTargetStation: Int = 0,
    val selectedUserId: Int = 0,
    val sensorOffMask: Int = 0,
    val firmwareVersion: String = "--",
    val updatedAtMs: Long = 0L
) {
    val isAdminActive: Boolean get() = adminSecondsLeft > 0
    val isPendingConfirm: Boolean get() = pendingSecondsLeft > 0
    fun isSensorEnabled(sensor: SensorId): Boolean = sensor.isEnabled(sensorOffMask)
}

data class RawTelemetry(
    val pa: Int = 0,
    val pb: Int = 0,
    val mcpA: Int = 0,
    val mcpB: Int = 0,
    val lightRaw: Int = 0,
    val roll10: Int = 0,
    val pitch10: Int = 0,
    val dhtValid: Boolean = false,
    val temp10: Int = 0,
    val humidity10: Int = 0,
    val audioFailed: Boolean = false,
    val rfidVersion: String = "00",
    val updatedAtMs: Long = 0L
) {
    // Bit mappings strictly matching firmware/a1/include/config.h & platform.c
    val beamBlocked: Boolean get() = (pa and (1 shl 12)) == 0         // PA12, BEAM_ACTIVE_HIGH=0
    val obstacleDetected: Boolean get() = (pb and (1 shl 8)) == 0     // PB8, OBSTACLE_ACTIVE_HIGH=0
    val collisionActive: Boolean get() = (pb and (1 shl 12)) != 0     // PB12 active-high
    val estopActive: Boolean get() = (pb and (1 shl 13)) != 0         // PB13 active-high
    val lidSwitchClosed: Boolean get() = (pb and (1 shl 14)) == 0     // PB14, LID_CLOSED_HIGH=0

    val motorDirBits: Int get() = mcpA and 0x0F                       // GPA0..3
    val lightOutputOn: Boolean get() = (mcpA and (1 shl 5)) != 0      // GPA5
    val audioBusy: Boolean get() = (mcpA and (1 shl 6)) == 0          // GPA6, AUDIO_BUSY_HIGH=0

    // C1 bench-verified 3-way tracker (LINE_ACTIVE_HIGH=1): white paper (LED ON)=0, black tape (LED OFF)=1
    val lineLeft: Boolean get() = (mcpB and (1 shl 0)) != 0           // GPB0
    val lineCenter: Boolean get() = (mcpB and (1 shl 1)) != 0         // GPB1
    val lineRight: Boolean get() = (mcpB and (1 shl 2)) != 0          // GPB2
    val nearDetected: Boolean get() = (mcpB and (1 shl 3)) == 0       // GPB3, NEAR_ACTIVE_HIGH=0
    val encoderSwPressed: Boolean get() = (mcpB and (1 shl 4)) == 0   // GPB4 active-low
    val modeKeyPressed: Boolean get() = (mcpB and (1 shl 5)) != 0     // GPB5 active-high
    val backKeyPressed: Boolean get() = (mcpB and (1 shl 6)) != 0     // GPB6 active-high

    val rollDeg: Float get() = roll10 / 10f
    val pitchDeg: Float get() = pitch10 / 10f
    val tempC: Float get() = temp10 / 10f
    val humidityPct: Float get() = humidity10 / 10f
}

data class SmartBinUser(
    val id: Int,
    val uid: String,
    val role: UserRole,
    val status: UserStatus,
    val points: Long,
    val count: Long
)

data class TransactionLog(
    val userId: Int,
    val seq: Long,
    val type: TxType?,
    val typeCode: Int,
    val delta: Long,
    val pointsAfter: Long,
    val countAfter: Long,
    val bootId: Long,
    val uptimeMs: Long,
    val isConfig: Boolean = false
)

data class UserQueryResult(
    val id: Int,
    val points: Long,
    val count: Long,
    val status: UserStatus,
    val isDirectReply: Boolean
)

data class CardSwipeEvent(
    val uid: String,
    val userId: Int? = null,
    val points: Long? = null,
    val count: Long? = null,
    val status: UserStatus? = null,
    val timestampMs: Long = System.currentTimeMillis()
)

data class CardBlockTestState(
    val statusMessage: String = "未开始测试",
    val originalHex: String = "",
    val readbackHex: String = "",
    val verifiedOk: Boolean? = null
)

enum class TerminalDirection { TX, RX, SYS }

data class TerminalEntry(
    val timestamp: String,
    val direction: TerminalDirection,
    val text: String
)

enum class MoveDirection(val wireChar: Char, val label: String) {
    FORWARD('F', "前进"),
    BACKWARD('B', "后退"),
    LEFT('L', "左转"),
    RIGHT('R', "右转")
}
