package com.smartbin.control.ui.model3d

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin
import kotlin.math.sqrt

data class Vec3(val x: Float, val y: Float, val z: Float)

data class Face3D(
    val p0: Vec3,
    val p1: Vec3,
    val p2: Vec3,
    val p3: Vec3?, // null for triangle, non-null for quad
    val colorRgb: Int,
    val layer: MeshLayer = MeshLayer.SOLID,
    val specular: Float = 0.16f,
    val edgeDarken: Float = 0.28f,
    val edgeMask: Int = 0x0F,
    val depthBias: Float = 0f
)

enum class MeshLayer {
    CHASSIS,
    PCB_INTERIOR,
    UPPER_SHELL,
    UPPER_MODULE,
    SOLID,
    LID_MOVING,
    GLOW_LED
}

data class Camera3D(
    val yawDeg: Float = -42f,    // horizontal azimuth around Z axis (degrees)
    val pitchDeg: Float = 24f,   // elevation angle above XY plane (-30..82 degrees)
    val zoom: Float = 1.0f,
    val center: Vec3 = Vec3(154f, 110f, 116f)
)

data class ProjectedPoint(
    val sx: Float,
    val sy: Float,
    val depth: Float // larger = closer to camera
)

data class ProjectedFace(
    val x0: Float, val y0: Float,
    val x1: Float, val y1: Float,
    val x2: Float, val y2: Float,
    val x3: Float, val y3: Float,
    val isQuad: Boolean,
    val depth: Float,
    val shadedArgb: Int,
    val edgeArgb: Int,
    val edgeMask: Int = 0x0F
)

enum class GutterSide { LEFT, RIGHT }

data class CalloutLayoutInput(
    val key: String,
    val anchorX: Float,
    val anchorY: Float,
    val depth: Float,
    val preferredSide: GutterSide? = null
)

data class CalloutLayoutSlot(
    val key: String,
    val side: GutterSide,
    val centerY: Float,
    val anchorX: Float,
    val anchorY: Float,
    val isFrontFacing: Boolean
)

/**
 * Pure-Kotlin real-time 3D geometry & orthographic-perspective hybrid projection engine
 * for the SmartBin C1 100 mm cart (exact millimeter dimensions from C1 CAD).
 */
object SmartBin3DEngine {

    private const val DEG2RAD = (PI / 180.0).toFloat()

    // Base world-space coordinate system:
    // +X = front (bumper/console), +Y = right/servo side, +Z = up, lower deck bottom Z = 0.
    private val staticBaseFaces: List<Face3D> by lazy { buildStaticBaseFaces() }

    /**
     * Build dynamic faces (lid, pushrod, glowing white LED) for current lid angle & LED state.
     */
    fun buildSceneFaces(lidOpenDeg: Float, ledLit: Boolean, hideUpperShell: Boolean): List<Face3D> {
        val out = ArrayList<Face3D>(staticBaseFaces.size + 80)
        for (f in staticBaseFaces) {
            if (hideUpperShell && (
                    f.layer == MeshLayer.UPPER_SHELL ||
                    f.layer == MeshLayer.UPPER_MODULE ||
                    f.layer == MeshLayer.LID_MOVING
                )
            ) {
                continue
            }
            out.add(f)
        }
        if (!hideUpperShell) {
            appendDynamicLidFaces(out, lidOpenDeg.coerceIn(0f, 65f))
            // White 5mm LED illumination lamp (changes brightness dynamically!)
            val ledColor = if (ledLit) 0xFEF08A else 0xCBD5E1
            addBox(out, 233f, 57f, 230f, 244f, 69f, 242f, 0xE0A53A, MeshLayer.UPPER_MODULE, 0.18f)
            addBox(out, 244f, 60f, 233f, 249f, 66f, 239f, ledColor, MeshLayer.GLOW_LED, 0.45f)
        }
        return out
    }

    /**
     * Project a 3D world point onto 2D viewport coordinates using current Camera3D.
     */
    fun projectPoint(
        p: Vec3,
        cam: Camera3D,
        viewportW: Float,
        viewportH: Float,
        baseSpanMm: Float = 470f
    ): ProjectedPoint {
        val yaw = cam.yawDeg * DEG2RAD
        val pitch = cam.pitchDeg * DEG2RAD
        val cy = cos(yaw)
        val sy = sin(yaw)
        val cp = cos(pitch)
        val sp = sin(pitch)

        // Camera forward direction (from target toward viewer)
        val dirX = cp * cy
        val dirY = cp * sy
        val dirZ = sp

        // Camera screen-right = normalize(worldUp x dir) = (-sy, cy, 0)
        val rightX = -sy
        val rightY = cy

        // Camera screen-up = dir x right = (-sp*cy, -sp*sy, cp)
        val upX = -sp * cy
        val upY = -sp * sy
        val upZ = cp

        val dx = p.x - cam.center.x
        val dy = p.y - cam.center.y
        val dz = p.z - cam.center.z

        val camRight = dx * rightX + dy * rightY
        val camUp = dx * upX + dy * upY + dz * upZ
        val depth = dx * dirX + dy * dirY + dz * dirZ

        // Subtle perspective foreshortening (~12%) makes 3D rotation feel genuinely solid & dimensional
        val camDist = 1150f
        val persp = camDist / (camDist - depth).coerceAtLeast(350f)

        val scale = (min(viewportW, viewportH) / baseSpanMm) * cam.zoom * persp
        val sx = viewportW * 0.5f + camRight * scale
        val syScreen = viewportH * 0.5f - camUp * scale
        return ProjectedPoint(sx, syScreen, depth)
    }

    /**
     * Project, shade, backface-cull, and painter-sort all 3D faces for a single 60 FPS frame.
     */
    fun renderProjectedFaces(
        faces: List<Face3D>,
        cam: Camera3D,
        viewportW: Float,
        viewportH: Float,
        upperShellAlpha: Float = 1.0f,
        baseSpanMm: Float = 470f
    ): List<ProjectedFace> {
        val yaw = cam.yawDeg * DEG2RAD
        val pitch = cam.pitchDeg * DEG2RAD
        val cy = cos(yaw)
        val sy = sin(yaw)
        val cp = cos(pitch)
        val sp = sin(pitch)

        val dirX = cp * cy
        val dirY = cp * sy
        val dirZ = sp
        val rightX = -sy
        val rightY = cy
        val upX = -sp * cy
        val upY = -sp * sy
        val upZ = cp

        // Two-light camera-relative studio rig (keeps model brightly & evenly lit at all 360 deg!)
        val l1x = normalizeX(dirX * 0.72f - rightX * 0.45f + upX * 0.52f, dirY * 0.72f - rightY * 0.45f + upY * 0.52f, dirZ * 0.72f + upZ * 0.52f)
        val l1y = normalizeY(dirX * 0.72f - rightX * 0.45f + upX * 0.52f, dirY * 0.72f - rightY * 0.45f + upY * 0.52f, dirZ * 0.72f + upZ * 0.52f)
        val l1z = normalizeZ(dirX * 0.72f - rightX * 0.45f + upX * 0.52f, dirY * 0.72f - rightY * 0.45f + upY * 0.52f, dirZ * 0.72f + upZ * 0.52f)

        val l2x = normalizeX(dirX * 0.35f + rightX * 0.75f + upX * 0.25f, dirY * 0.35f + rightY * 0.75f + upY * 0.25f, dirZ * 0.35f + upZ * 0.25f)
        val l2y = normalizeY(dirX * 0.35f + rightX * 0.75f + upX * 0.25f, dirY * 0.35f + rightY * 0.75f + upY * 0.25f, dirZ * 0.35f + upZ * 0.25f)
        val l2z = normalizeZ(dirX * 0.35f + rightX * 0.75f + upX * 0.25f, dirY * 0.35f + rightY * 0.75f + upY * 0.25f, dirZ * 0.35f + upZ * 0.25f)

        val baseScale = (min(viewportW, viewportH) / baseSpanMm) * cam.zoom
        val halfW = viewportW * 0.5f
        val halfH = viewportH * 0.5f
        val camDist = 1150f

        val result = ArrayList<ProjectedFace>(faces.size)

        for (i in faces.indices) {
            val f = faces[i]
            // Compute world face normal (p1 - p0) x (p2 - p0)
            val ux = f.p1.x - f.p0.x
            val uy = f.p1.y - f.p0.y
            val uz = f.p1.z - f.p0.z
            val vx = f.p2.x - f.p0.x
            val vy = f.p2.y - f.p0.y
            val vz = f.p2.z - f.p0.z
            var nx = uy * vz - uz * vy
            var ny = uz * vx - ux * vz
            var nz = ux * vy - uy * vx
            val nLen = sqrt(nx * nx + ny * ny + nz * nz)
            if (nLen < 1e-5f) continue
            nx /= nLen; ny /= nLen; nz /= nLen

            val ndotCam = nx * dirX + ny * dirY + nz * dirZ
            // Backface cull opaque solid faces unless translucent X-ray shell
            val isTranslucent = f.layer == MeshLayer.UPPER_SHELL && upperShellAlpha < 0.99f
            if (ndotCam <= -0.02f && !isTranslucent) continue
            if (ndotCam < 0f) {
                nx = -nx; ny = -ny; nz = -nz
            }

            // Project vertices
            val p0dx = f.p0.x - cam.center.x; val p0dy = f.p0.y - cam.center.y; val p0dz = f.p0.z - cam.center.z
            val z0 = p0dx * dirX + p0dy * dirY + p0dz * dirZ
            val s0 = baseScale * (camDist / (camDist - z0).coerceAtLeast(350f))
            val x0 = halfW + (p0dx * rightX + p0dy * rightY) * s0
            val y0 = halfH - (p0dx * upX + p0dy * upY + p0dz * upZ) * s0

            val p1dx = f.p1.x - cam.center.x; val p1dy = f.p1.y - cam.center.y; val p1dz = f.p1.z - cam.center.z
            val z1 = p1dx * dirX + p1dy * dirY + p1dz * dirZ
            val s1 = baseScale * (camDist / (camDist - z1).coerceAtLeast(350f))
            val x1 = halfW + (p1dx * rightX + p1dy * rightY) * s1
            val y1 = halfH - (p1dx * upX + p1dy * upY + p1dz * upZ) * s1

            val p2dx = f.p2.x - cam.center.x; val p2dy = f.p2.y - cam.center.y; val p2dz = f.p2.z - cam.center.z
            val z2 = p2dx * dirX + p2dy * dirY + p2dz * dirZ
            val s2 = baseScale * (camDist / (camDist - z2).coerceAtLeast(350f))
            val x2 = halfW + (p2dx * rightX + p2dy * rightY) * s2
            val y2 = halfH - (p2dx * upX + p2dy * upY + p2dz * upZ) * s2

            val x3: Float
            val y3: Float
            val avgDepth: Float
            val isQuad = f.p3 != null
            if (f.p3 != null) {
                val p3dx = f.p3.x - cam.center.x; val p3dy = f.p3.y - cam.center.y; val p3dz = f.p3.z - cam.center.z
                val z3 = p3dx * dirX + p3dy * dirY + p3dz * dirZ
                val s3 = baseScale * (camDist / (camDist - z3).coerceAtLeast(350f))
                x3 = halfW + (p3dx * rightX + p3dy * rightY) * s3
                y3 = halfH - (p3dx * upX + p3dy * upY + p3dz * upZ) * s3
                avgDepth = (z0 + z1 + z2 + z3) * 0.25f
            } else {
                x3 = x2; y3 = y2
                avgDepth = (z0 + z1 + z2) / 3f
            }

            // Studio shading
            val d1 = max(0f, nx * l1x + ny * l1y + nz * l1z)
            val d2 = max(0f, nx * l2x + ny * l2y + nz * l2z)
            val hemi = 0.28f + 0.08f * (0.5f + 0.5f * nz)
            val shade = if (f.layer == MeshLayer.GLOW_LED) 1.05f else (hemi + 0.62f * d1 + 0.22f * d2)
            val spec = if (f.layer == MeshLayer.GLOW_LED) 0f else (d1 * d1 * d1 * d1 * f.specular)

            val baseR = (f.colorRgb shr 16) and 0xFF
            val baseG = (f.colorRgb shr 8) and 0xFF
            val baseB = f.colorRgb and 0xFF

            val rr = min(255, (baseR * shade + 255f * spec).toInt())
            val gg = min(255, (baseG * shade + 255f * spec).toInt())
            val bb = min(255, (baseB * shade + 255f * spec).toInt())

            val alphaFloat = if (f.layer == MeshLayer.UPPER_SHELL) upperShellAlpha else 1.0f
            val aInt = (alphaFloat.coerceIn(0.08f, 1f) * 255f).toInt()
            val shadedArgb = (aInt shl 24) or (rr shl 16) or (gg shl 8) or bb

            val edgeK = 1f - f.edgeDarken
            val er = (rr * edgeK).toInt()
            val eg = (gg * edgeK).toInt()
            val eb = (bb * edgeK).toInt()
            val edgeAlpha = (min(1f, alphaFloat * 1.15f) * 210f).toInt()
            val edgeArgb = (edgeAlpha shl 24) or (er shl 16) or (eg shl 8) or eb

            val sortDepth = avgDepth + if (ndotCam > 0f) f.depthBias else 0f
            result.add(ProjectedFace(x0, y0, x1, y1, x2, y2, x3, y3, isQuad, sortDepth, shadedArgb, edgeArgb, f.edgeMask))
        }

        // Painter's algorithm: far to near
        result.sortBy { it.depth }
        return result
    }

    /**
     * Dynamic anti-overlap, anti-crossing gutter layout for rotating 3D callouts.
     * Splits labels dynamically into left & right columns by projected X, balances column counts,
     * sorts strictly by projected Y (eliminating crossing leader lines!), and relaxes vertical
     * spacing so ZERO badges ever overlap or clip outside [topBound, bottomBound].
     */
    fun layoutCallouts(
        inputs: List<CalloutLayoutInput>,
        centerX: Float,
        topBound: Float,
        bottomBound: Float,
        minSpacing: Float
    ): List<CalloutLayoutSlot> {
        if (inputs.isEmpty()) return emptyList()

        val sortedByX = inputs.sortedBy { it.anchorX }
        val leftList = mutableListOf<CalloutLayoutInput>()
        val rightList = mutableListOf<CalloutLayoutInput>()

        for (item in sortedByX) {
            val side = when {
                item.anchorX < centerX - 6f -> GutterSide.LEFT
                item.anchorX > centerX + 6f -> GutterSide.RIGHT
                item.preferredSide != null -> item.preferredSide
                leftList.size <= rightList.size -> GutterSide.LEFT
                else -> GutterSide.RIGHT
            }
            if (side == GutterSide.LEFT) leftList.add(item) else rightList.add(item)
        }

        // Balance columns so neither side overflows vertically (max ceiling(N/2) per side)
        val maxPerSide = (inputs.size + 1) / 2
        while (leftList.size > maxPerSide) {
            val move = leftList.maxBy { it.anchorX }
            leftList.remove(move)
            rightList.add(move)
        }
        while (rightList.size > maxPerSide) {
            val move = rightList.minBy { it.anchorX }
            rightList.remove(move)
            leftList.add(move)
        }

        val medianDepth = inputs.map { it.depth }.sorted()[inputs.size / 2]

        fun solveColumn(col: List<CalloutLayoutInput>, side: GutterSide): List<CalloutLayoutSlot> {
            if (col.isEmpty()) return emptyList()
            val byY = col.sortedBy { it.anchorY }
            val n = byY.size
            val span = (bottomBound - topBound).coerceAtLeast(1f)
            val gap = if (n > 1) min(minSpacing, span / (n - 1)) else 0f
            val ys = FloatArray(n) { i -> byY[i].anchorY.coerceIn(topBound, bottomBound) }

            // Forward + backward relaxation pass guarantees strict non-overlap & stays within bounds
            for (pass in 0 until 4) {
                for (i in 1 until n) {
                    if (ys[i] - ys[i - 1] < gap) ys[i] = ys[i - 1] + gap
                }
                if (ys[n - 1] > bottomBound) {
                    ys[n - 1] = bottomBound
                    for (i in n - 2 downTo 0) {
                        if (ys[i + 1] - ys[i] < gap) ys[i] = ys[i + 1] - gap
                    }
                }
                if (ys[0] < topBound) {
                    ys[0] = topBound
                    for (i in 1 until n) {
                        if (ys[i] - ys[i - 1] < gap) ys[i] = ys[i - 1] + gap
                    }
                }
            }

            return byY.mapIndexed { idx, item ->
                CalloutLayoutSlot(
                    key = item.key,
                    side = side,
                    centerY = ys[idx].coerceIn(topBound, bottomBound),
                    anchorX = item.anchorX,
                    anchorY = item.anchorY,
                    isFrontFacing = item.depth >= medianDepth - 35f
                )
            }
        }

        return solveColumn(leftList, GutterSide.LEFT) + solveColumn(rightList, GutterSide.RIGHT)
    }

    // ---- 3D Geometry Builders (exact C1 100 mm world coordinates in mm) ----

    private fun normalizeX(x: Float, y: Float, z: Float): Float {
        val l = sqrt(x * x + y * y + z * z); return if (l > 1e-6f) x / l else 0f
    }

    private fun normalizeY(x: Float, y: Float, z: Float): Float {
        val l = sqrt(x * x + y * y + z * z); return if (l > 1e-6f) y / l else 0f
    }

    private fun normalizeZ(x: Float, y: Float, z: Float): Float {
        val l = sqrt(x * x + y * y + z * z); return if (l > 1e-6f) z / l else 1f
    }

    private fun rotYAbout(p: Vec3, cx: Float, cz: Float, deg: Float): Vec3 {
        val r = deg * DEG2RAD
        val co = cos(r)
        val si = sin(r)
        val dx = p.x - cx
        val dz = p.z - cz
        return Vec3(cx + dx * co - dz * si, p.y, cz + dx * si + dz * co)
    }

    private fun lerpVec(a: Vec3, b: Vec3, t: Float): Vec3 =
        Vec3(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t, a.z + (b.z - a.z) * t)

    private fun addQuadSubdivided(
        out: MutableList<Face3D>,
        p0: Vec3, p1: Vec3, p2: Vec3, p3: Vec3,
        uSteps: Int, vSteps: Int,
        hex: Int,
        layer: MeshLayer,
        spec: Float,
        depthBias: Float = 0f
    ) {
        if (uSteps <= 1 && vSteps <= 1) {
            out.add(Face3D(p0, p1, p2, p3, hex, layer, spec, edgeMask = 0x0F, depthBias = depthBias))
            return
        }
        for (iu in 0 until uSteps) {
            val u0 = iu.toFloat() / uSteps
            val u1 = (iu + 1).toFloat() / uSteps
            val b0 = lerpVec(p0, p1, u0)
            val b1 = lerpVec(p0, p1, u1)
            val t0 = lerpVec(p3, p2, u0)
            val t1 = lerpVec(p3, p2, u1)
            for (iv in 0 until vSteps) {
                val v0 = iv.toFloat() / vSteps
                val v1 = (iv + 1).toFloat() / vSteps
                val q0 = lerpVec(b0, t0, v0)
                val q1 = lerpVec(b1, t1, v0)
                val q2 = lerpVec(b1, t1, v1)
                val q3 = lerpVec(b0, t0, v1)
                var mask = 0
                if (iv == 0) mask = mask or 1
                if (iu == uSteps - 1) mask = mask or 2
                if (iv == vSteps - 1) mask = mask or 4
                if (iu == 0) mask = mask or 8
                out.add(Face3D(q0, q1, q2, q3, hex, layer, spec, edgeMask = mask, depthBias = depthBias))
            }
        }
    }

    private fun addBox(
        out: MutableList<Face3D>,
        x0: Float, y0: Float, z0: Float,
        x1: Float, y1: Float, z1: Float,
        hex: Int,
        layer: MeshLayer = MeshLayer.SOLID,
        spec: Float = 0.16f,
        rotDeg: Float = 0f,
        rcx: Float = 0f,
        rcz: Float = 0f,
        subdivX: Int = 1,
        subdivY: Int = 1,
        subdivZ: Int = 1,
        depthBias: Float = 0f
    ) {
        val raw = arrayOf(
            Vec3(x0, y0, z0), Vec3(x1, y0, z0), Vec3(x1, y1, z0), Vec3(x0, y1, z0),
            Vec3(x0, y0, z1), Vec3(x1, y0, z1), Vec3(x1, y1, z1), Vec3(x0, y1, z1)
        )
        val v = if (abs(rotDeg) > 0.01f) {
            Array(8) { i -> rotYAbout(raw[i], rcx, rcz, rotDeg) }
        } else raw

        addQuadSubdivided(out, v[0], v[3], v[2], v[1], subdivY, subdivX, hex, layer, spec, depthBias) // -Z
        addQuadSubdivided(out, v[4], v[5], v[6], v[7], subdivX, subdivY, hex, layer, spec, depthBias) // +Z
        addQuadSubdivided(out, v[0], v[1], v[5], v[4], subdivX, subdivZ, hex, layer, spec, depthBias) // -Y
        addQuadSubdivided(out, v[3], v[7], v[6], v[2], subdivZ, subdivX, hex, layer, spec, depthBias) // +Y
        addQuadSubdivided(out, v[0], v[4], v[7], v[3], subdivZ, subdivY, hex, layer, spec, depthBias) // -X
        addQuadSubdivided(out, v[1], v[2], v[6], v[5], subdivY, subdivZ, hex, layer, spec, depthBias) // +X
    }

    /** axis: 0 = X, 1 = Y, 2 = Z */
    private fun addCylinder(
        out: MutableList<Face3D>,
        cx: Float, cy: Float, cz: Float,
        r: Float, len: Float,
        axis: Int,
        segs: Int,
        hex: Int,
        layer: MeshLayer = MeshLayer.SOLID,
        spec: Float = 0.18f
    ) {
        val step = (2.0 * PI / segs).toFloat()
        for (i in 0 until segs) {
            val a0 = i * step
            val a1 = (i + 1) * step
            val c0 = cos(a0) * r; val s0 = sin(a0) * r
            val c1 = cos(a1) * r; val s1 = sin(a1) * r
            val p0: Vec3; val p1: Vec3; val q0: Vec3; val q1: Vec3; val cap0: Vec3; val cap1: Vec3
            when (axis) {
                2 -> {
                    cap0 = Vec3(cx, cy, cz); cap1 = Vec3(cx, cy, cz + len)
                    p0 = Vec3(cx + c0, cy + s0, cz); p1 = Vec3(cx + c1, cy + s1, cz)
                    q0 = Vec3(cx + c0, cy + s0, cz + len); q1 = Vec3(cx + c1, cy + s1, cz + len)
                }

                1 -> {
                    // Right-handed around +Y uses (X, -Z) so outward normals face away from cylinder axis
                    cap0 = Vec3(cx, cy, cz); cap1 = Vec3(cx, cy + len, cz)
                    p0 = Vec3(cx + c0, cy, cz - s0); p1 = Vec3(cx + c1, cy, cz - s1)
                    q0 = Vec3(cx + c0, cy + len, cz - s0); q1 = Vec3(cx + c1, cy + len, cz - s1)
                }

                else -> {
                    cap0 = Vec3(cx, cy, cz); cap1 = Vec3(cx + len, cy, cz)
                    p0 = Vec3(cx, cy + c0, cz + s0); p1 = Vec3(cx, cy + c1, cz + s1)
                    q0 = Vec3(cx + len, cy + c0, cz + s0); q1 = Vec3(cx + len, cy + c1, cz + s1)
                }
            }
            out.add(Face3D(p0, p1, q1, q0, hex, layer, spec, edgeDarken = 0.15f))
            out.add(Face3D(cap0, p1, p0, null, hex, layer, spec, edgeDarken = 0.08f))
            out.add(Face3D(cap1, q0, q1, null, hex, layer, spec, edgeDarken = 0.08f))
        }
    }

    private fun buildStaticBaseFaces(): List<Face3D> {
        val f = ArrayList<Face3D>(520)

        // ==================== 1. LOWER CHASSIS & DRIVE ====================
        // Metallic slate base deck (0..280 x 0..220 x 0..5), subdivided 4x3 for clean painter sort
        addBox(f, 0f, 4f, 0f, 280f, 216f, 5.5f, 0xB8C6D4, MeshLayer.CHASSIS, 0.16f, subdivX = 4, subdivY = 3)

        // 4 vertical white nylon standoffs (Z=5.5..65)
        val posts = listOf(30f to 25f, 30f to 195f, 250f to 25f, 250f to 195f)
        for ((px, py) in posts) {
            addBox(f, px - 3.5f, py - 3.5f, 5.5f, px + 3.5f, py + 3.5f, 65f, 0xE2E8F0, MeshLayer.CHASSIS, 0.12f)
        }

        // Left & Right TT Gear Motors + Black Rubber Drive Wheels (R=32.5mm, X=96, Z=-20)
        addBox(f, 70f, 6f, -24f, 122f, 26f, 0f, 0x5B56A8, MeshLayer.CHASSIS, 0.15f)
        addBox(f, 70f, 194f, -24f, 122f, 214f, 0f, 0x5B56A8, MeshLayer.CHASSIS, 0.15f)
        addBox(f, 76f, 10f, -28f, 118f, 32f, -8f, 0xEAB308, MeshLayer.CHASSIS, 0.22f)
        addBox(f, 76f, 188f, -28f, 118f, 210f, -8f, 0xEAB308, MeshLayer.CHASSIS, 0.22f)

        // Left wheel (Y = -25..-1)
        addCylinder(f, 96f, -25f, -20f, 32.5f, 24f, 1, 14, 0x262D36, MeshLayer.CHASSIS, 0.08f)
        addCylinder(f, 96f, -26.5f, -20f, 19f, 27f, 1, 12, 0xEAB308, MeshLayer.CHASSIS, 0.22f)
        // Right wheel (Y = 221..245)
        addCylinder(f, 96f, 221f, -20f, 32.5f, 24f, 1, 14, 0x262D36, MeshLayer.CHASSIS, 0.08f)
        addCylinder(f, 96f, 219.5f, -20f, 19f, 27f, 1, 12, 0xEAB308, MeshLayer.CHASSIS, 0.22f)

        // Front Swivel Caster + H4 riser (X=240, Y=110)
        addBox(f, 228f, 88f, -24f, 252f, 132f, 0f, 0x0F766E, MeshLayer.CHASSIS, 0.15f)
        addBox(f, 230f, 90f, -29f, 250f, 130f, -24f, 0xD97706, MeshLayer.CHASSIS, 0.15f)
        addCylinder(f, 240f, 102f, -41f, 11.5f, 16f, 1, 10, 0x334155, MeshLayer.CHASSIS, 0.14f)

        // 3-Channel Infrared Line Tracker Bar (X=185, Y=74..146, Z=-44)
        addBox(f, 178f, 74f, -38f, 192f, 146f, 0f, 0x0E7490, MeshLayer.CHASSIS, 0.15f)
        addBox(f, 174f, 76f, -45f, 198f, 144f, -38f, 0x1D4ED8, MeshLayer.CHASSIS, 0.22f)
        for (i in -1..1) {
            addBox(f, 182f, 106f + i * 22f, -50f, 190f, 114f + i * 22f, -45f, 0x0F172A, MeshLayer.CHASSIS, 0.12f)
        }

        // Front Red Collision Bumper Bar 13B + Flexure Mounts
        addBox(f, 254f, 52f, 5.5f, 294f, 68f, 18f, 0xB84752, MeshLayer.CHASSIS, 0.15f)
        addBox(f, 254f, 152f, 5.5f, 294f, 168f, 18f, 0xB84752, MeshLayer.CHASSIS, 0.15f)
        addBox(f, 293f, 40f, 6f, 309f, 180f, 21f, 0xDC3545, MeshLayer.CHASSIS, 0.24f)

        // Front IR Obstacle Sensor (X=262..286, Y=182..204)
        addBox(f, 260f, 182f, 5.5f, 280f, 205f, 16f, 0xBD7955, MeshLayer.CHASSIS, 0.15f)
        addBox(f, 266f, 185f, 11f, 285f, 201f, 19f, 0x1D4ED8, MeshLayer.CHASSIS, 0.22f)
        addBox(f, 285f, 187f, 13f, 291f, 191f, 17f, 0x1E293B, MeshLayer.CHASSIS, 0.30f)
        addBox(f, 285f, 195f, 13f, 291f, 199f, 17f, 0xE2E8F0, MeshLayer.CHASSIS, 0.35f)

        // ==================== 2. PURPLE C1 100x100 PCB & POWER BAY ====================
        addBox(f, 46f, 69f, 27f, 146f, 169f, 29.5f, 0x6D28D9, MeshLayer.PCB_INTERIOR, 0.26f, subdivX = 3, subdivY = 3)
        // PCB modules: STM32 Blue Pill, HC-05 + golden antenna, TB6612, MCP23017, MPU6050, DFPlayer, NOR
        addBox(f, 58f, 86f, 29.5f, 112f, 108f, 37.5f, 0x1E40AF, MeshLayer.PCB_INTERIOR, 0.24f, depthBias = 3f) // STM32
        addBox(f, 76f, 92f, 37.5f, 88f, 104f, 39.8f, 0x1E293B, MeshLayer.PCB_INTERIOR, 0.20f, depthBias = 5f)  // MCU IC
        addBox(f, 55f, 134f, 29.5f, 94f, 154f, 38.5f, 0x0284C7, MeshLayer.PCB_INTERIOR, 0.22f, depthBias = 3f) // HC-05
        addBox(f, 55f, 136f, 38.5f, 67f, 152f, 41.0f, 0xF59E0B, MeshLayer.PCB_INTERIOR, 0.32f, depthBias = 5f) // HC-05 antenna
        addBox(f, 110f, 126f, 29.5f, 134f, 150f, 39.0f, 0xBE123C, MeshLayer.PCB_INTERIOR, 0.22f, depthBias = 3f)// TB6612
        addBox(f, 112f, 82f, 29.5f, 138f, 108f, 37.5f, 0x0F766E, MeshLayer.PCB_INTERIOR, 0.20f, depthBias = 3f) // MCP23017
        addBox(f, 92f, 112f, 29.5f, 108f, 126f, 36.5f, 0x2563EB, MeshLayer.PCB_INTERIOR, 0.22f, depthBias = 3f) // MPU6050
        addBox(f, 64f, 112f, 29.5f, 86f, 128f, 39.5f, 0x1E293B, MeshLayer.PCB_INTERIOR, 0.24f, depthBias = 3f)  // DFPlayer
        addBox(f, 116f, 110f, 29.5f, 132f, 122f, 35.5f, 0x334155, MeshLayer.PCB_INTERIOR, 0.20f, depthBias = 3f)// NOR Flash

        // 2S Blue Lithium Battery Pack in tray (X=134..220, Y=10..56)
        addBox(f, 133f, 8f, 5.5f, 221f, 58f, 13f, 0x4E86AE, MeshLayer.PCB_INTERIOR, 0.15f)
        addBox(f, 138f, 13f, 13f, 214f, 32f, 30f, 0x2563EB, MeshLayer.PCB_INTERIOR, 0.28f)
        addBox(f, 138f, 34f, 13f, 214f, 53f, 30f, 0x1D4ED8, MeshLayer.PCB_INTERIOR, 0.28f)

        // 5V Buck Converter Module (X=184..225, Y=174..200)
        addBox(f, 183f, 174f, 5.5f, 225f, 200f, 11f, 0x6476A6, MeshLayer.PCB_INTERIOR, 0.15f)
        addBox(f, 186f, 176f, 11f, 222f, 198f, 16f, 0x059669, MeshLayer.PCB_INTERIOR, 0.22f)
        addBox(f, 196f, 181f, 16f, 208f, 193f, 23f, 0x1E293B, MeshLayer.PCB_INTERIOR, 0.20f)

        // Round Speaker in vertical purple mount (X=246..265, Y=90..150, Z=5.5..50)
        addBox(f, 246f, 90f, 5.5f, 261f, 150f, 50f, 0x7C3AED, MeshLayer.PCB_INTERIOR, 0.18f)
        addCylinder(f, 259f, 120f, 28f, 18.5f, 6f, 0, 12, 0x1E293B, MeshLayer.PCB_INTERIOR, 0.24f)

        // ==================== 3. UPPER MONOLITHIC BODY U01 (HOLLOW BIN!) ====================
        // Upper platform deck (World: X=20..260, Y=15..205, Z=65..70)
        addBox(f, 20f, 15f, 65f, 260f, 205f, 70f, 0x7E9FB8, MeshLayer.UPPER_SHELL, 0.14f, subdivX = 3, subdivY = 3)

        // 4 hollow bin walls (outer X=70..230, Y=35..185, Z=70..250; wall thickness 5mm), subdivided 3x3
        addBox(f, 70f, 35f, 70f, 75f, 185f, 250f, 0x6F93AD, MeshLayer.UPPER_SHELL, 0.14f, subdivY = 3, subdivZ = 3)   // Rear wall
        addBox(f, 225f, 35f, 70f, 230f, 185f, 250f, 0x6F93AD, MeshLayer.UPPER_SHELL, 0.14f, subdivY = 3, subdivZ = 3) // Front wall
        addBox(f, 75f, 35f, 70f, 225f, 40f, 250f, 0x6A8EA8, MeshLayer.UPPER_SHELL, 0.14f, subdivX = 3, subdivZ = 3)   // Left wall
        addBox(f, 75f, 180f, 70f, 225f, 185f, 250f, 0x6A8EA8, MeshLayer.UPPER_SHELL, 0.14f, subdivX = 3, subdivZ = 3) // Right wall

        // Internal Ultrasonic Crossbeam + HC-SR04 Twin Silver Cylinders (X=96..114, Y=40..180, Z=231..235)
        addBox(f, 96f, 40f, 231f, 114f, 180f, 235f, 0x8BA9BF, MeshLayer.UPPER_MODULE, 0.14f, subdivY = 3)
        addBox(f, 97f, 88f, 229f, 113f, 132f, 236f, 0x1D4ED8, MeshLayer.UPPER_MODULE, 0.25f)
        addCylinder(f, 105f, 97f, 217f, 7.5f, 13f, 2, 10, 0xCBD5E1, MeshLayer.UPPER_MODULE, 0.45f)
        addCylinder(f, 105f, 123f, 217f, 7.5f, 13f, 2, 10, 0xCBD5E1, MeshLayer.UPPER_MODULE, 0.45f)

        // Integral Front Console Housing + Deep Blue Cover U02 (subdivided 3x3 so OLED/buttons/RC522 never clip!)
        addBox(f, 230f, 42f, 70f, 265f, 178f, 187f, 0x5E829E, MeshLayer.UPPER_SHELL, 0.15f, subdivY = 3, subdivZ = 3)
        addBox(f, 265f, 44f, 73f, 273f, 176f, 185f, 0x2F628A, MeshLayer.UPPER_MODULE, 0.20f, subdivY = 3, subdivZ = 3)

        // Red Mushroom E-Stop Button on Top Ledge of Front Console (World: 250, 67, 187..212)
        addCylinder(f, 250f, 67f, 187f, 13f, 7f, 2, 12, 0xFACC15, MeshLayer.UPPER_MODULE, 0.22f)
        addCylinder(f, 250f, 67f, 194f, 18f, 13f, 2, 14, 0xDC2626, MeshLayer.UPPER_MODULE, 0.30f)

        // 0.96" OLED Screen on Front Cover (Y=134..171, Z=147..172)
        addBox(f, 273f, 134f, 147f, 276.5f, 171f, 172f, 0x0F172A, MeshLayer.UPPER_MODULE, 0.35f, depthBias = 6f)
        addBox(f, 276.5f, 138f, 163f, 277.8f, 167f, 168f, 0x38BDF8, MeshLayer.UPPER_MODULE, 0.10f, depthBias = 9f)
        addBox(f, 276.5f, 138f, 154f, 277.8f, 158f, 159f, 0x34D399, MeshLayer.UPPER_MODULE, 0.10f, depthBias = 9f)

        // EC11 Silver Rotary Encoder Knob
        addCylinder(f, 273f, 108f, 158f, 9.5f, 13f, 0, 12, 0x94A3B8, MeshLayer.UPPER_MODULE, 0.42f)

        // Blue MODE & Red BACK Buttons
        addCylinder(f, 273f, 156f, 114f, 7.5f, 6f, 0, 10, 0x2563EB, MeshLayer.UPPER_MODULE, 0.30f)
        addCylinder(f, 273f, 132f, 114f, 7.5f, 6f, 0, 10, 0xDC2626, MeshLayer.UPPER_MODULE, 0.30f)

        // RC522 RFID Contactless Tap Zone
        addBox(f, 273f, 54f, 86f, 276f, 110f, 134f, 0x1E293B, MeshLayer.UPPER_MODULE, 0.22f, depthBias = 6f)
        addBox(f, 276f, 64f, 96f, 277.2f, 100f, 124f, 0x0F766E, MeshLayer.UPPER_MODULE, 0.20f, depthBias = 9f)

        // Top Approach IR Proximity Sensor (U07)
        addBox(f, 245f, 98f, 214f, 261f, 122f, 223f, 0xD99330, MeshLayer.UPPER_MODULE, 0.20f)
        addBox(f, 252f, 103f, 223f, 257f, 108f, 229f, 0x1E293B, MeshLayer.UPPER_MODULE, 0.30f)
        addBox(f, 252f, 113f, 223f, 257f, 118f, 229f, 0xE2E8F0, MeshLayer.UPPER_MODULE, 0.35f)

        // Closed-Lid Microswitch (U09)
        addBox(f, 231f, 146f, 230f, 244f, 164f, 244f, 0xB85463, MeshLayer.UPPER_MODULE, 0.18f)

        // Side-Wall Sensors: Left & Right F3 Chute Beam Caps, Blue DHT11, Indigo Photoresistor
        addBox(f, 160f, 20f, 203f, 180f, 35f, 223f, 0x0D9488, MeshLayer.UPPER_MODULE, 0.22f)  // Left F3
        addBox(f, 160f, 185f, 203f, 180f, 200f, 223f, 0x0D9488, MeshLayer.UPPER_MODULE, 0.22f)// Right F3
        addBox(f, 100f, 18f, 148f, 122f, 35f, 174f, 0x38BDF8, MeshLayer.UPPER_MODULE, 0.22f)  // DHT11
        addBox(f, 156f, 20f, 148f, 178f, 35f, 170f, 0x4F46E5, MeshLayer.UPPER_MODULE, 0.22f)  // Photoresistor
        addBox(f, 163f, 15f, 155f, 171f, 20f, 163f, 0xF59E0B, MeshLayer.UPPER_MODULE, 0.35f)  // LDR cell

        // Rear Hinges (D02) + Integral SG90 Blue Servo Saddle on rear-right corner
        addBox(f, 60f, 69f, 244f, 70f, 87f, 257f, 0x0F766E, MeshLayer.UPPER_MODULE, 0.20f)
        addBox(f, 60f, 133f, 244f, 70f, 151f, 257f, 0x0F766E, MeshLayer.UPPER_MODULE, 0.20f)
        addBox(f, 16f, 183f, 236f, 40f, 198f, 260f, 0x2563EB, MeshLayer.UPPER_MODULE, 0.28f)  // SG90 blue body
        addBox(f, 22f, 198f, 247f, 30f, 204f, 254f, 0xF8FAFC, MeshLayer.UPPER_MODULE, 0.20f)  // White horn hub

        return f
    }

    private fun appendDynamicLidFaces(out: MutableList<Face3D>, lidOpenDeg: Float) {
        val ax = 66.5f
        val az = 253.5f
        // Main warm amber-gold lid skin + rear torsion beam + front finger tab
        addBox(out, 66.5f, 34f, 250f, 236f, 186f, 255.5f, 0xE0A43E, MeshLayer.LID_MOVING, 0.22f, lidOpenDeg, ax, az, subdivX = 3, subdivY = 3)
        addBox(out, 66.5f, 36f, 255.5f, 82f, 184f, 260f, 0xC98A27, MeshLayer.LID_MOVING, 0.20f, lidOpenDeg, ax, az)
        addBox(out, 234f, 92f, 250f, 245f, 128f, 254.5f, 0xE0A43E, MeshLayer.LID_MOVING, 0.22f, lidOpenDeg, ax, az)
        // Drive horn ear + emerald 41mm pushrod D06
        addBox(out, 66.5f, 186f, 250f, 82f, 192f, 270f, 0xC98A27, MeshLayer.LID_MOVING, 0.20f, lidOpenDeg, ax, az)
        addBox(out, 25f, 195f, 250f, 76f, 200f, 255f, 0x10B981, MeshLayer.LID_MOVING, 0.24f, lidOpenDeg * 0.48f, 25f, 250f)
    }
}
