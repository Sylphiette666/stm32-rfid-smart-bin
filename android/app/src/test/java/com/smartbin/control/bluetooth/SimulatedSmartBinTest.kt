package com.smartbin.control.bluetooth

import com.smartbin.control.protocol.ProtocolParser
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.take
import kotlinx.coroutines.flow.toList
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SimulatedSmartBinTest {

    @Test
    fun simulator_supportsFullWorkflowAndSafetyInterlocks() = runBlocking {
        val sim = SimulatedSmartBinTransport()
        sim.startDemo()
        try {
            // Query STATUS & CFG
            val statusDeferred = async { sim.incomingLines.take(1).toList() }
            delay(20)
            sim.sendLine("STATUS")
            val st = ProtocolParser.parseStatusLine(statusDeferred.await().first())!!
            assertEquals(false, st.armed)

            // Arm + Manual mode + Move + Watchdog timeout
            val armDef = async { sim.incomingLines.take(2).toList() }
            delay(20)
            sim.sendLine("ARM CONFIRM")
            assertTrue(armDef.await().any { it == "OK" })

            val modeDef = async { sim.incomingLines.take(1).toList() }
            delay(20)
            sim.sendLine("MODE MANUAL")
            assertEquals("OK", modeDef.await().first())

            val moveDef = async { sim.incomingLines.take(1).toList() }
            delay(20)
            sim.sendLine("MOVE F 20")
            assertEquals("OK", moveDef.await().first())

            // Clean release stop via MOVE F 0 must NOT latch F_STOP
            val stopZeroDef = async { sim.incomingLines.take(1).toList() }
            delay(20)
            sim.sendLine("MOVE F 0")
            assertEquals("OK", stopZeroDef.await().first())

            val stCleanDef = async { sim.incomingLines.take(1).toList() }
            delay(20)
            sim.sendLine("STATUS")
            val stClean = ProtocolParser.parseStatusLine(stCleanDef.await().first())!!
            assertEquals(0L, stClean.faultMask)

            // Restart driving and wait past 300 ms watchdog -> F_COMMAND (bit 10) must latch
            val move2Def = async { sim.incomingLines.take(1).toList() }
            delay(20)
            sim.sendLine("MOVE F 20")
            assertEquals("OK", move2Def.await().first())

            delay(380)
            val st2Def = async { sim.incomingLines.take(1).toList() }
            delay(20)
            sim.sendLine("STATUS")
            val st2 = ProtocolParser.parseStatusLine(st2Def.await().first())!!
            assertTrue((st2.faultMask and (1L shl 10)) != 0L)

            // Clear fault
            val clrDef = async { sim.incomingLines.take(1).toList() }
            delay(20)
            sim.sendLine("CLEAR")
            assertEquals("OK", clrDef.await().first())

            // Volume command without admin
            val volDef = async { sim.incomingLines.take(2).toList() }
            delay(20)
            sim.sendLine("VOLUME 60")
            val volLines = volDef.await()
            assertTrue(volLines.any { it == "VOLUME 60/100 SAVED" })

            // Sensor toggle off/on + C1 line polarity check
            val sOffDef = async { sim.incomingLines.take(1).toList() }
            delay(20)
            sim.sendLine("SENSOR 4 0")
            assertEquals("OK", sOffDef.await().first())

            val cfgDef = async { sim.incomingLines.take(1).toList() }
            delay(20)
            sim.sendLine("CFG")
            val cfg = ProtocolParser.parseCfgLine(cfgDef.await().first())!!
            assertEquals(1 shl 4, cfg.sensorOffMask)

            val rawDef = async { sim.incomingLines.take(1).toList() }
            delay(20)
            sim.sendLine("RAW")
            val raw = ProtocolParser.parseRawLine(rawDef.await().first())!!
            assertEquals(false, raw.lineLeft)
            assertEquals(true, raw.lineCenter)
            assertEquals(false, raw.lineRight)

            // Users CSV fast export
            val usersDef = async { sim.incomingLines.take(6).toList() }
            delay(20)
            sim.sendLine("USERS")
            val uLines = usersDef.await()
            assertTrue(uLines.first().startsWith("kind,id,"))
            assertEquals("END", uLines.last())
        } finally {
            sim.disconnect()
        }
    }
}
