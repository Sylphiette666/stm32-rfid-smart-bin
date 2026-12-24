package com.smartbin.control.protocol

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ProtocolParserTest {

    @Test
    fun parseStatusLine_decodesAllFieldsAndFaultBits() {
        val line = "OK STATUS MODE=MANUAL FAULT=00000283 ARM=1 LID=7 VBAT=8118 SEQ=42 STORE=2 " +
            "MCP=1 MPU=1 RFID=1 NOR=684017 OLED=1 FULL=NO RANGE=168 LOOP_MAX_MS=5"
        val st = ProtocolParser.parseStatusLine(line, nowMs = 1000L)
        assertNotNull(st)
        st!!
        assertEquals(OperatingMode.MANUAL, st.mode)
        assertEquals(0x283L, st.faultMask)
        assertTrue(st.armed)
        assertEquals(LidState.HELD, st.lidState)
        assertEquals(8118, st.vbatMv)
        assertEquals(42L, st.seq)
        assertEquals(StoreState.READY, st.storeState)
        assertTrue(st.mcpOnline && st.mpuOnline && st.rfidOnline && st.oledOnline)
        assertEquals("684017", st.norJedec)
        assertEquals(FullState.NO, st.fullState)
        assertEquals(168, st.rangeMm)
        assertEquals(5L, st.loopMaxMs)
        assertEquals(
            listOf(FaultBit.ESTOP, FaultBit.COLLISION, FaultBit.OBSTACLE, FaultBit.STOP),
            st.activeFaults
        )
    }

    @Test
    fun parseCfgLine_decodesSettingsAndInteractiveFlags() {
        val line = "OK CFG CLOSE=1400 OPEN=1720 FULL=65 CLEAR=85 PWM=25 LON=2700 LOFF=2000 " +
            "ADC=1012 ROLL0=-15 PITCH0=8 CAL=1 MUTE=0 VOL=80 LMODE=1 LIGHT=1 ADMIN=47 " +
            "PEND=22 PTYPE=8 REG=0 HOLD=1 DEPARM=2 SERVO=1520 ST=1/2 SEL=3 SOFF=051 VER=C1-0.1.0-SPK"
        val cfg = ProtocolParser.parseCfgLine(line, nowMs = 2000L)
        assertNotNull(cfg)
        cfg!!
        assertEquals(1400, cfg.closeUs)
        assertEquals(1720, cfg.openUs)
        assertEquals(65, cfg.fullMm)
        assertEquals(85, cfg.clearMm)
        assertEquals(25, cfg.pwmMax)
        assertEquals(2700, cfg.lightOn)
        assertEquals(2000, cfg.lightOff)
        assertEquals(1012, cfg.adcScale)
        assertEquals(-15, cfg.rollZero)
        assertEquals(8, cfg.pitchZero)
        assertTrue(cfg.calibrated)
        assertFalse(cfg.mute)
        assertEquals(80, cfg.volume)
        assertEquals(LightMode.MANUAL_ON, cfg.lightMode)
        assertTrue(cfg.lightOnNow)
        assertEquals(47, cfg.adminSecondsLeft)
        assertTrue(cfg.isAdminActive)
        assertEquals(22, cfg.pendingSecondsLeft)
        assertEquals(TxType.ROLE, cfg.pendingTxType)
        assertFalse(cfg.registerWaiting)
        assertEquals(HoldReason.BEAM, cfg.holdReason)
        assertEquals(2, cfg.depositArmedUserId)
        assertEquals(1520, cfg.servoPulseUs)
        assertEquals(1, cfg.lineStationsPassed)
        assertEquals(2, cfg.lineTargetStation)
        assertEquals(3, cfg.selectedUserId)
        assertEquals(0x051, cfg.sensorOffMask)
        assertFalse(cfg.isSensorEnabled(SensorId.RANGE))
        assertFalse(cfg.isSensorEnabled(SensorId.NEAR))
        assertFalse(cfg.isSensorEnabled(SensorId.OBS))
        assertTrue(cfg.isSensorEnabled(SensorId.LINE))
        assertEquals("C1-0.1.0-SPK", cfg.firmwareVersion)
    }

    @Test
    fun parseRawLine_decodesGpioAndMcpPolarities() {
        // PA12=0 (beam blocked), PB8=0 (obstacle), PB12=1 (collision), PB13=1 (estop), PB14=0 (lid closed)
        // MCP_A: bit5=1 (light on), bit6=0 (audio busy) => 0x20
        // MCP_B (C1 LINE_ACTIVE_HIGH=1: black tape/LED off=1, white/LED on=0):
        //   bit0=1 (line L black), bit1=0 (C white), bit2=1 (line R black), bit3=0 (near), bit4=0 (enc pressed),
        //   bit5=1 (MODE pressed), bit6=0 (BACK idle) => 0b0010_0101 = 0x25
        val line = "RAW PA=0000 PB=3000 MCP_A=20 MCP_B=25 LIGHT=2950 ROLL10=-45 PITCH10=123 " +
            "DHT=1 TEMP10=256 RH10=612 AUDIO_FAIL=0 RF_VER=92"
        val raw = ProtocolParser.parseRawLine(line, nowMs = 3000L)
        assertNotNull(raw)
        raw!!
        assertTrue(raw.beamBlocked)
        assertTrue(raw.obstacleDetected)
        assertTrue(raw.collisionActive)
        assertTrue(raw.estopActive)
        assertTrue(raw.lidSwitchClosed)
        assertTrue(raw.lightOutputOn)
        assertTrue(raw.audioBusy)
        assertTrue(raw.lineLeft)
        assertFalse(raw.lineCenter)
        assertTrue(raw.lineRight)
        assertTrue(raw.nearDetected)
        assertTrue(raw.encoderSwPressed)
        assertTrue(raw.modeKeyPressed)
        assertFalse(raw.backKeyPressed)
        assertEquals(-4.5f, raw.rollDeg, 0.01f)
        assertEquals(12.3f, raw.pitchDeg, 0.01f)
        assertTrue(raw.dhtValid)
        assertEquals(25.6f, raw.tempC, 0.01f)
        assertEquals(61.2f, raw.humidityPct, 0.01f)
        assertEquals("92", raw.rfidVersion)
    }

    @Test
    fun parseCsvAndCardAndQueryLines() {
        assertEquals(CsvRow.Header, ProtocolParser.parseCsvLine("kind,id,uid_or_seq,role_or_type,state_or_delta,points,count,boot,uptime"))
        val uRow = ProtocolParser.parseCsvLine("USER,2,7F318E04,0,1,28,33,,") as CsvRow.UserRow
        assertEquals(2, uRow.user.id)
        assertEquals("7F318E04", uRow.user.uid)
        assertEquals(UserRole.USER, uRow.user.role)
        assertEquals(UserStatus.ACTIVE, uRow.user.status)
        assertEquals(28L, uRow.user.points)
        assertEquals(33L, uRow.user.count)

        val lRow = ProtocolParser.parseCsvLine("LOG,2,18,4,-5,23,33,4,93500") as CsvRow.LogRow
        assertEquals(TxType.REDEEM, lRow.log.type)
        assertEquals(-5L, lRow.log.delta)
        assertEquals(18L, lRow.log.seq)

        val cRow = ProtocolParser.parseCsvLine("CONFIG,,19,5,,,,,") as CsvRow.LogRow
        assertTrue(cRow.log.isConfig)
        assertEquals(19L, cRow.log.seq)
        assertEquals(CsvRow.End, ProtocolParser.parseCsvLine("END"))

        assertEquals("A4B2C910", ProtocolParser.parseCardLine("CARD a4b2c910"))
        assertNull(ProtocolParser.parseCardLine("CARD_TEST: hi"))

        val q = ProtocolParser.parseUserQueryLine("OK USER 3 POINTS 19 COUNT 19 STATE 1")
        assertNotNull(q)
        assertTrue(q!!.isDirectReply)
        assertEquals(3, q.id)
        assertEquals(19L, q.points)
    }

    @Test
    fun sanitizeCommand_rejectsNonAsciiAndOverlongLines() {
        assertEquals("STATUS", ProtocolParser.sanitizeCommand("  STATUS\r\n"))
        assertNull(ProtocolParser.sanitizeCommand("   "))
        assertNull(ProtocolParser.sanitizeCommand("测试中文"))
        assertNull(ProtocolParser.sanitizeCommand("A".repeat(121)))
        assertNull(ProtocolParser.sanitizeCommand("MOVE\tF 20"))
    }
}
