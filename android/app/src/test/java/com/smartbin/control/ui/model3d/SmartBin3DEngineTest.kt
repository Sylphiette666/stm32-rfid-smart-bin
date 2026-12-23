package com.smartbin.control.ui.model3d

import com.smartbin.control.ui.components.SmartBinModuleId
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SmartBin3DEngineTest {

    @Test
    fun buildSceneFaces_handlesLidAndChassisIsolation() {
        val fullClosed = SmartBin3DEngine.buildSceneFaces(lidOpenDeg = 0f, ledLit = false, hideUpperShell = false)
        val fullOpen = SmartBin3DEngine.buildSceneFaces(lidOpenDeg = 56f, ledLit = true, hideUpperShell = false)
        val chassisOnly = SmartBin3DEngine.buildSceneFaces(lidOpenDeg = 0f, ledLit = false, hideUpperShell = true)

        assertTrue("Full model should have rich 3D geometry", fullClosed.size > 300)
        assertEquals("Opening lid keeps same face count", fullClosed.size, fullOpen.size)
        assertTrue("Chassis view removes upper shell and lid faces", chassisOnly.size < fullClosed.size)
        assertTrue(
            "Chassis view contains no UPPER_SHELL, UPPER_MODULE, or LID_MOVING faces",
            chassisOnly.none {
                it.layer == MeshLayer.UPPER_SHELL ||
                    it.layer == MeshLayer.UPPER_MODULE ||
                    it.layer == MeshLayer.LID_MOVING
            }
        )

        // Verify opening lid (+56 deg) lifts lid front Z upward
        val closedMaxLidZ = fullClosed
            .filter { it.layer == MeshLayer.LID_MOVING }
            .maxOf { maxOf(it.p0.z, it.p1.z, it.p2.z, it.p3?.z ?: it.p2.z) }
        val openMaxLidZ = fullOpen
            .filter { it.layer == MeshLayer.LID_MOVING }
            .maxOf { maxOf(it.p0.z, it.p1.z, it.p2.z, it.p3?.z ?: it.p2.z) }
        assertTrue(
            "Opened lid Z ($openMaxLidZ) should rise well above closed lid Z ($closedMaxLidZ)",
            openMaxLidZ > closedMaxLidZ + 80f
        )
    }

    @Test
    fun renderProjectedFaces_painterSortedAndSupportsXrayTranslucency() {
        val faces = SmartBin3DEngine.buildSceneFaces(lidOpenDeg = 30f, ledLit = true, hideUpperShell = false)
        val cam = Camera3D(yawDeg = -42f, pitchDeg = 24f, zoom = 0.90f)

        val opaque = SmartBin3DEngine.renderProjectedFaces(faces, cam, 900f, 1070f, upperShellAlpha = 1.0f, baseSpanMm = 590f)
        val xray = SmartBin3DEngine.renderProjectedFaces(faces, cam, 900f, 1070f, upperShellAlpha = 0.26f, baseSpanMm = 590f)

        assertTrue(opaque.isNotEmpty())
        assertTrue("X-ray keeps backfaces of upper shell so count >= opaque", xray.size >= opaque.size)

        // Verify painter Z-order (non-decreasing depth) and finite screen coordinates
        for (i in opaque.indices) {
            val f = opaque[i]
            assertTrue(f.x0.isFinite() && f.y0.isFinite() && f.x1.isFinite() && f.y1.isFinite())
            if (i > 0) {
                assertTrue("Painter sort order violated at index $i", opaque[i - 1].depth <= f.depth)
            }
        }

        // Verify X-ray emits translucent alpha (< 128) on upper shell faces
        val hasTranslucent = xray.any { ((it.shadedArgb ushr 24) and 0xFF) < 128 }
        assertTrue("X-ray mode must produce translucent upper shell faces", hasTranslucent)
    }

    @Test
    fun layoutCallouts_zeroOverlapZeroClipAcrossFull360Sweep() {
        val fullModules = listOf(
            SmartBinModuleId.LID_SERVO,
            SmartBinModuleId.ULTRASONIC,
            SmartBinModuleId.F3_BEAM,
            SmartBinModuleId.DHT11,
            SmartBinModuleId.LIGHT_LED,
            SmartBinModuleId.DRIVE_BATTERY,
            SmartBinModuleId.NEAR_IR,
            SmartBinModuleId.ESTOP,
            SmartBinModuleId.OLED_PANEL,
            SmartBinModuleId.RFID_RC522,
            SmartBinModuleId.SPEAKER_AUDIO,
            SmartBinModuleId.BUMPER_TRACK
        )

        val stageW = 900f
        val stageH = 1070f
        val topBound = 130f
        val bottomBound = 940f
        val minSpacing = 105f

        val pitches = listOf(-25f, 0f, 24f, 55f, 80f)
        for (pitch in pitches) {
            for (yawInt in 0 until 360 step 15) {
                val cam = Camera3D(yawDeg = yawInt.toFloat(), pitchDeg = pitch, zoom = 0.90f)
                val inputs = fullModules.map { mod ->
                    val pt = SmartBin3DEngine.projectPoint(mod.worldPos, cam, stageW, stageH, 590f)
                    CalloutLayoutInput(
                        key = mod.name,
                        anchorX = pt.sx,
                        anchorY = pt.sy,
                        depth = pt.depth
                    )
                }

                val slots = SmartBin3DEngine.layoutCallouts(
                    inputs = inputs,
                    centerX = stageW * 0.5f,
                    topBound = topBound,
                    bottomBound = bottomBound,
                    minSpacing = minSpacing
                )

                assertEquals("All 12 modules must remain visible at yaw=$yawInt pitch=$pitch", 12, slots.size)
                val left = slots.filter { it.side == GutterSide.LEFT }
                val right = slots.filter { it.side == GutterSide.RIGHT }
                assertTrue("Left gutter balanced (<=6) at yaw=$yawInt", left.size <= 6)
                assertTrue("Right gutter balanced (<=6) at yaw=$yawInt", right.size <= 6)

                for (col in listOf(left, right)) {
                    for (i in col.indices) {
                        assertTrue(
                            "Slot within vertical bounds at yaw=$yawInt pitch=$pitch",
                            col[i].centerY >= topBound - 0.1f && col[i].centerY <= bottomBound + 0.1f
                        )
                        if (i > 0) {
                            val gap = col[i].centerY - col[i - 1].centerY
                            assertTrue(
                                "Non-overlapping vertical spacing violated ($gap < $minSpacing) at yaw=$yawInt pitch=$pitch",
                                gap >= minSpacing - 0.15f
                            )
                            assertTrue(
                                "Anchor Y monotonic order prevents crossing leader lines",
                                col[i].anchorY >= col[i - 1].anchorY - 1e-4f
                            )
                        }
                    }
                }
            }
        }
    }
}
