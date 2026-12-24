package com.smartbin.control.protocol

sealed interface CsvRow {
    data object Header : CsvRow
    data class UserRow(val user: SmartBinUser) : CsvRow
    data class LogRow(val log: TransactionLog) : CsvRow
    data object End : CsvRow
}

object ProtocolParser {

    /**
     * Firmware serial_line() rejects any byte < 32 or > 126 and sets F_COMMAND + motor_off().
     * Always sanitize outgoing commands to strict printable ASCII <= 120 bytes.
     */
    fun sanitizeCommand(raw: String): String? {
        val trimmed = raw.replace("\r", "").replace("\n", "").trim()
        if (trimmed.isEmpty() || trimmed.length > 120) return null
        if (trimmed.any { it.code < 32 || it.code > 126 }) return null
        return trimmed
    }

    private fun parseKeyValues(body: String): Map<String, String> {
        val result = LinkedHashMap<String, String>()
        for (token in body.split(' ')) {
            val eq = token.indexOf('=')
            if (eq > 0 && eq < token.length - 1) {
                result[token.substring(0, eq)] = token.substring(eq + 1)
            }
        }
        return result
    }

    fun parseStatusLine(line: String, nowMs: Long = System.currentTimeMillis()): StatusTelemetry? {
        if (!line.startsWith("OK STATUS ")) return null
        val kv = parseKeyValues(line.removePrefix("OK STATUS "))
        val mode = kv["MODE"] ?: return null
        return StatusTelemetry(
            mode = OperatingMode.fromWire(mode),
            faultMask = kv["FAULT"]?.toLongOrNull(16) ?: 0L,
            armed = kv["ARM"] == "1",
            lidState = LidState.fromCode(kv["LID"]?.toIntOrNull() ?: 0),
            vbatMv = kv["VBAT"]?.toIntOrNull() ?: 0,
            seq = kv["SEQ"]?.toLongOrNull() ?: 0L,
            storeState = StoreState.fromCode(kv["STORE"]?.toIntOrNull() ?: 5),
            mcpOnline = kv["MCP"] == "1",
            mpuOnline = kv["MPU"] == "1",
            rfidOnline = kv["RFID"] == "1",
            norJedec = kv["NOR"] ?: "000000",
            oledOnline = kv["OLED"] == "1",
            fullState = FullState.fromWire(kv["FULL"] ?: "UNKNOWN"),
            rangeMm = kv["RANGE"]?.toIntOrNull() ?: 0,
            loopMaxMs = kv["LOOP_MAX_MS"]?.toLongOrNull() ?: 0L,
            updatedAtMs = nowMs
        )
    }

    fun parseCfgLine(line: String, nowMs: Long = System.currentTimeMillis()): ConfigTelemetry? {
        if (!line.startsWith("OK CFG ")) return null
        val kv = parseKeyValues(line.removePrefix("OK CFG "))
        if (!kv.containsKey("CLOSE")) return null
        val stParts = (kv["ST"] ?: "0/0").split('/')
        val ptype = kv["PTYPE"]?.toIntOrNull() ?: 0
        return ConfigTelemetry(
            closeUs = kv["CLOSE"]?.toIntOrNull() ?: 1500,
            openUs = kv["OPEN"]?.toIntOrNull() ?: 1500,
            fullMm = kv["FULL"]?.toIntOrNull() ?: 65,
            clearMm = kv["CLEAR"]?.toIntOrNull() ?: 85,
            pwmMax = kv["PWM"]?.toIntOrNull() ?: 25,
            lightOn = kv["LON"]?.toIntOrNull() ?: 2700,
            lightOff = kv["LOFF"]?.toIntOrNull() ?: 2000,
            adcScale = kv["ADC"]?.toIntOrNull() ?: 1000,
            rollZero = kv["ROLL0"]?.toIntOrNull() ?: 0,
            pitchZero = kv["PITCH0"]?.toIntOrNull() ?: 0,
            calibrated = kv["CAL"] == "1",
            mute = kv["MUTE"] == "1",
            volume = kv["VOL"]?.toIntOrNull() ?: 100,
            lightMode = LightMode.fromCode(kv["LMODE"]?.toIntOrNull() ?: 0),
            lightOnNow = kv["LIGHT"] == "1",
            adminSecondsLeft = kv["ADMIN"]?.toIntOrNull() ?: 0,
            pendingSecondsLeft = kv["PEND"]?.toIntOrNull() ?: 0,
            pendingTxType = if (ptype > 0) TxType.fromCode(ptype) else null,
            registerWaiting = kv["REG"] == "1",
            holdReason = HoldReason.fromCode(kv["HOLD"]?.toIntOrNull() ?: 0),
            depositArmedUserId = kv["DEPARM"]?.toIntOrNull() ?: 0,
            servoPulseUs = kv["SERVO"]?.toIntOrNull() ?: 0,
            lineStationsPassed = stParts.getOrNull(0)?.toIntOrNull() ?: 0,
            lineTargetStation = stParts.getOrNull(1)?.toIntOrNull() ?: 0,
            selectedUserId = kv["SEL"]?.toIntOrNull() ?: 0,
            sensorOffMask = kv["SOFF"]?.toIntOrNull(16) ?: 0,
            firmwareVersion = kv["VER"] ?: "--",
            updatedAtMs = nowMs
        )
    }

    fun parseRawLine(line: String, nowMs: Long = System.currentTimeMillis()): RawTelemetry? {
        if (!line.startsWith("RAW ")) return null
        val kv = parseKeyValues(line.removePrefix("RAW "))
        if (!kv.containsKey("PA") || !kv.containsKey("PB")) return null
        return RawTelemetry(
            pa = kv["PA"]?.toIntOrNull(16) ?: 0,
            pb = kv["PB"]?.toIntOrNull(16) ?: 0,
            mcpA = kv["MCP_A"]?.toIntOrNull(16) ?: 0,
            mcpB = kv["MCP_B"]?.toIntOrNull(16) ?: 0,
            lightRaw = kv["LIGHT"]?.toIntOrNull() ?: 0,
            roll10 = kv["ROLL10"]?.toIntOrNull() ?: 0,
            pitch10 = kv["PITCH10"]?.toIntOrNull() ?: 0,
            dhtValid = kv["DHT"] == "1",
            temp10 = kv["TEMP10"]?.toIntOrNull() ?: 0,
            humidity10 = kv["RH10"]?.toIntOrNull() ?: 0,
            audioFailed = kv["AUDIO_FAIL"] == "1",
            rfidVersion = kv["RF_VER"] ?: "00",
            updatedAtMs = nowMs
        )
    }

    private val userQueryRegex = Regex("""^(OK )?USER (\d+) POINTS (\d+) COUNT (\d+) STATE (\d+)$""")

    fun parseUserQueryLine(line: String): UserQueryResult? {
        val m = userQueryRegex.matchEntire(line) ?: return null
        return UserQueryResult(
            id = m.groupValues[2].toInt(),
            points = m.groupValues[3].toLong(),
            count = m.groupValues[4].toLong(),
            status = UserStatus.fromCode(m.groupValues[5].toInt()),
            isDirectReply = m.groupValues[1].isNotEmpty()
        )
    }

    fun parseCardLine(line: String): String? {
        if (!line.startsWith("CARD ")) return null
        val uid = line.removePrefix("CARD ").trim()
        if (uid.length !in 8..20 || !uid.all { it in '0'..'9' || it in 'A'..'F' || it in 'a'..'f' }) {
            return null
        }
        return uid.uppercase()
    }

    fun parseCardBlockLine(line: String): Pair<String, String>? {
        return when {
            line.startsWith("CARD_ORIGINAL ") -> "ORIGINAL" to line.removePrefix("CARD_ORIGINAL ").trim()
            line.startsWith("CARD_READBACK ") -> "READBACK" to line.removePrefix("CARD_READBACK ").trim()
            else -> null
        }
    }

    fun parseCsvLine(line: String): CsvRow? {
        if (line == "END") return CsvRow.End
        if (line.startsWith("kind,id,")) return CsvRow.Header
        val parts = line.split(',')
        return when (parts.firstOrNull()) {
            "USER" -> {
                if (parts.size < 7) return null
                val id = parts[1].toIntOrNull() ?: return null
                val uid = parts[2]
                val role = UserRole.fromCode(parts[3].toIntOrNull() ?: 0)
                val status = UserStatus.fromCode(parts[4].toIntOrNull() ?: 1)
                val points = parts[5].toLongOrNull() ?: 0L
                val count = parts[6].toLongOrNull() ?: 0L
                CsvRow.UserRow(SmartBinUser(id, uid, role, status, points, count))
            }

            "CONFIG" -> {
                if (parts.size < 4) return null
                val seq = parts[2].toLongOrNull() ?: return null
                val typeCode = parts[3].toIntOrNull() ?: TxType.CONFIG.code
                CsvRow.LogRow(
                    TransactionLog(
                        userId = 0,
                        seq = seq,
                        type = TxType.fromCode(typeCode),
                        typeCode = typeCode,
                        delta = 0L,
                        pointsAfter = 0L,
                        countAfter = 0L,
                        bootId = 0L,
                        uptimeMs = 0L,
                        isConfig = true
                    )
                )
            }

            "LOG" -> {
                if (parts.size < 9) return null
                val uid = parts[1].toIntOrNull() ?: 0
                val seq = parts[2].toLongOrNull() ?: return null
                val typeCode = parts[3].toIntOrNull() ?: 0
                val delta = parts[4].toLongOrNull() ?: 0L
                val pts = parts[5].toLongOrNull() ?: 0L
                val cnt = parts[6].toLongOrNull() ?: 0L
                val boot = parts[7].toLongOrNull() ?: 0L
                val uptime = parts[8].toLongOrNull() ?: 0L
                CsvRow.LogRow(
                    TransactionLog(
                        userId = uid,
                        seq = seq,
                        type = TxType.fromCode(typeCode),
                        typeCode = typeCode,
                        delta = delta,
                        pointsAfter = pts,
                        countAfter = cnt,
                        bootId = boot,
                        uptimeMs = uptime,
                        isConfig = false
                    )
                )
            }

            else -> null
        }
    }

    fun translateFirmwareMessage(line: String): String {
        if (line.startsWith("VOLUME ") && line.endsWith(" SAVED")) {
            return "音量已保存：${line.removePrefix("VOLUME ").removeSuffix(" SAVED")}"
        }
        if (line.startsWith("BOOT ")) {
            return "设备已启动（默认锁定）：$line"
        }
        return when (line) {
            "OK" -> "指令执行成功"
            "OK STOP" -> "已执行紧急停车并取消待办"
            "OK CANCEL" -> "已取消当前待办/导出"
            "OK COMMITTED" -> "记录已成功写入外部 NOR 存储"
            "OK BEEP QUEUED" -> "喇叭提示音已触发"
            "OK CARD_WRITE_VERIFY" -> "测试卡块 4 写入并回读校验通过"
            "DEPOSIT +1 COMMITTED" -> "投放有效！用户积分 +1 已入账"
            "DEPOSIT READY: WAVE NEAR" -> "刷卡验证通过，请在顶部靠近传感器挥手开盖"
            "NO DEPOSIT" -> "本次开盖未检测到垃圾入桶，已关闭"
            "ADMIN AUTH 60 SECONDS" -> "管理员认证成功（有效期 60 秒）"
            "UNKNOWN CARD" -> "未注册卡片，无法操作"
            "ALREADY_REGISTERED" -> "该卡片已注册，无需重复登记"
            "CONFIRM REGISTER / BACK" -> "新卡已识别！请点击「确认」完成注册或「取消」"
            "CONFIRM / BACK CANCEL" -> "操作已准备就绪，请在 30 秒内点击「确认」提交"
            "SCAN NEW USER CARD" -> "请将新用户 RFID 卡贴近读卡器"
            "SCAN USER CARD IN QUERY" -> "请先切至查询模式并刷对应用户卡，再执行兑换"
            "COMMITTING" -> "正在写入外部 NOR Flash，请勿断电..."
            "CONFIRM EXPIRED" -> "确认已超时（30秒），操作自动取消"
            "PENDING CANCELLED BY CARD" -> "检测到新刷卡，原待确认操作已取消"
            "STOP / PENDING CANCELLED" -> "已停车并取消待确认操作"
            "ARRIVED" -> "自动循迹已到达目标回收站，切回投放模式"
            "BIN FULL" -> "告警：垃圾桶已满，请及时清理！"
            "LOW BATTERY" -> "告警：电池电压偏低（≤7.0V），请及时充电！"
            "BEAM BLOCKED / LID HELD" -> "关盖检测到投递口遮挡，桶盖已暂停保护"
            "BLOCKED: CLEAR THEN CLOSE" -> "投递口持续遮挡，请移开异物后手动关盖"
            "LID HELD: inspect, use CLOSE" -> "桶盖处于安全暂停状态，排查后点击「关盖」"
            "ARMED: bench calibration required" -> "执行器已解锁（请注意移动与舵机安全）"
            "EXPORT CANCELLED" -> "数据导出已取消"
            "LIGHT ON" -> "照明灯已打开"
            "LIGHT OFF" -> "照明灯已关闭（手动）"
            "LIGHT OFF AUTO" -> "照明灯已关闭（恢复自动光控）"
            "BUSY CARD IGNORED" -> "设备运行或开盖中，已忽略本次刷卡"
            "INIT: WAIT READY, SCAN ADMIN" -> "空账本初始化中，就绪后请刷管理员卡"
            "LOCAL SETUP: ADMIN_RECOVER" -> "已开启本机 60 秒恢复窗口，可执行管理员恢复"
            "ERR ARG/AUTH/BUSY/INTERLOCK" -> "指令被拒：请检查管理员授权、解锁状态、故障联锁或参数范围"
            "ERR DEPOSIT INTERLOCK" -> "投放被安全联锁拒绝（桶满/低电/未解锁/未标定或存在故障）"
            "ERR AUTH EXPIRED" -> "管理员授权已过期，请重新刷管理员卡"
            "ERR ADMIN REQUIRED" -> "需要管理员权限，请先在本机刷管理员卡"
            "ERR ADMIN/BUSY" -> "需要管理员权限且设备处于空闲静止状态"
            "ERR BALANCE OR BUSY" -> "积分余额不足或设备忙碌"
            "ERR CONFIRM EXPIRED/BUSY" -> "确认已超时、权限失效或设备忙碌"
            "ERR TRANSACTION REJECTED" -> "事务被拒绝（请检查状态或最后一位管理员保护）"
            "ERR STORAGE" -> "外部 NOR Flash 写入失败"
            "ERR BEEP 1 OR 2" -> "蜂鸣测试参数仅支持 1 或 2"
            "ERR BEEP DISARM AND IDLE" -> "请先锁定执行器且保持静止空闲再测喇叭"
            "ERR BEEP MUTED" -> "当前已静音或音量为 0，无法试听"
            "ERR AUDIO BUSY" -> "语音模块正忙，请稍后重试"
            "ERR PC ONLY" -> "当前烧录的固件尚未开启蓝牙端此指令，请烧录新版 C1 固件"
            "ERR CLASSIC_1K_REQUIRED" -> "卡块测试仅支持专用 MIFARE Classic 1K 测试卡"
            "ERR CARD_TEST FAILED/UNKNOWN" -> "卡块测试认证/通信失败"
            "ERR CARD_READ" -> "读卡块 4 失败"
            "ERR CARD_ACK" -> "写卡指令未应答"
            "ERR CARD_WRITE_UNKNOWN" -> "写卡数据阶段异常"
            "ERR CARD_VERIFY" -> "写卡后回读校验不一致"
            "ERR TOO_MANY_ARGS" -> "串口指令参数过多"
            "ERR STORAGE: NO AUTO FORMAT" -> "存储损坏保护，不会自动格式化"
            else -> line
        }
    }
}
