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

            // Wait past 300 ms watchdog -> F_COMMAND (bit 10) must latch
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
