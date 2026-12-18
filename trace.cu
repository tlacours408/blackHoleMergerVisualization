// Ray integration around black holes of total mass 1 (G = c = M = 1) in a superposed Kerr-Schild field.
//
// Each hole (mass m, dimensionless spin chi about +Z, a = chi m) adds its Kerr-Schild term to flat
// space: g^ab = eta^ab - sum f l^a l^b (kerrSchild.py states f and l). Photons follow Hamilton's
// equations for H = 1/2 g^ab p_a p_b = 0 with p_t = -1 held fixed (the holes are frozen for the frame):
// dx/dl = p - sum f s l and dp/dl = sum (1/2 s^2 grad f + f s grad(l) . p), with s = 1 + l . p.
// For one hole this is exact Kerr (exact Schwarzschild when chi = 0) in ingoing Kerr-Schild
// coordinates; with several holes it is an approximation that is poorest where two pull strongly.
// Rays are traced backward from the camera as future-directed photons around holes with flipped
// spin (time reversal; kerrSchild.tracedRows flips the spin before upload).
// Everything evaluated per integration step lives in this file.
//
// Disk: infinitely thin, in the z = 0 plane, gas on circular Keplerian orbits around the total
// mass at the origin (the barycenter). With two holes it is a circumbinary disk outside the orbit.
// Rays are traced backward from the camera; each crossing of the plane between the inner
// and outer radius adds emission and dims what lies behind it by the disk opacity.

#define outcomeEscaped 0
#define outcomeCaptured 1
#define outcomeStepLimit 2
// Disk opacity has blocked effectively all light from behind
#define outcomeAbsorbed 3

// Floats per hole in the holes array: x, y, z, mass, stretch, stretch axis x, y, z (unit), traced spin.
// merger.holeStride defines the same layout for the CPU side.
#define holeStride 9
// Beyond this radius (per unit mass of the nearest hole) steps grow with r squared, keeping far-field cost logarithmic
#define stepScaleRadius 10.0f
// Largest step as a fraction of r, so rays aimed at the hole cannot jump past it
#define maxStepFraction 0.1f
// Below this remaining transmittance nothing behind the disk can show
#define absorbedTransmittance 0.0001f
// Thin-disk temperature profile (r / r_in)^-3/4 (1 - sqrt(r_in / r))^1/4: zero at the inner edge,
// where the gas stops being held in orbit, peaking at 49/36 r_in
#define temperatureExponent -0.75f
// The profile's value at the peak, (36/49)^3/4 (1/7)^1/4, so the temperature setting is the peak
#define peakProfile 0.48787134f

// Turbulence: value noise in (log radius, orbital angle) with this many angular cells around the
// coarsest octave. The streak stretch sets the radial cell count, so cells are stretch times longer
// along the orbit than across it; differential rotation shears them into spirals over time.
#define turbulenceAngularCells 12
#define twoPi 6.28318530718f

// Gravitational-wave sheet: an illustration, not light. Layout of the sheet array (see
// renderer.sheetArguments): a header, then sheetSamples pairs of orbital phase and amplitude
// over retarded time relative to the frame, evenly spaced from tableStart by tableStep.
#define sheetBaseZ 0
#define sheetWaveHeight 1
#define sheetOrbitRadius 2
#define sheetSpacing 3
#define sheetRadius 4
#define sheetOpacity 5
#define sheetFill 6
#define sheetLine 9
#define sheetTableStart 12
#define sheetTableStep 13
#define sheetAmplitudeLimit 14
#define sheetFalloff 15
#define sheetHeaderSize 16
// Bisection halvings when refining a sheet crossing; 24 shrink a 60 M step below 1e-5 M
#define sheetBisections 24
// Grid line half-width as a fraction of the grid spacing
#define sheetLineHalfWidth 0.04f
// Fixed light for shading the sheet's ripples, and the share of light that ignores the slope
#define sheetLightX 0.4f
#define sheetLightY -0.3f
#define sheetLightZ 1.0f
#define sheetAmbient 0.35f

// Offset from a hole, with the part along its stretch axis shrunk by 1 + stretch. A stretched hole's
// field and horizon then reach 1 + stretch times farther along the axis, so its shadow is elongated.
// The ringdown illustration uses this; it is not a solution of Einstein's equations.
__device__ float3 holeOffset(float3 x, const float* h)
{
	float3 d = make_float3(x.x - h[0], x.y - h[1], x.z - h[2]);
	if (h[4] != 0.0f) {
		float along = d.x * h[5] + d.y * h[6] + d.z * h[7];
		float change = along / (1.0f + h[4]) - along;
		d.x += change * h[5];
		d.y += change * h[6];
		d.z += change * h[7];
	}
	return d;
}

// Shrink a gradient taken in a hole's stretched offset back to world coordinates. The stretch map
// is symmetric, so the chain rule applies the same shrink along the bar axis.
__device__ float3 unstretchGradient(float3 g, const float* h)
{
	if (h[4] != 0.0f) {
		float along = g.x * h[5] + g.y * h[6] + g.z * h[7];
		float change = along / (1.0f + h[4]) - along;
		g.x += change * h[5];
		g.y += change * h[6];
		g.z += change * h[7];
	}
	return g;
}

// Kerr-Schild radius of a hole at offset d: the root of r^4 - (rho^2 - a^2) r^2 - a^2 z^2 = 0
__device__ float kerrSchildRadius(float3 d, float spinSquared)
{
	float difference = d.x * d.x + d.y * d.y + d.z * d.z - spinSquared;
	return sqrtf(0.5f * difference + sqrtf(0.25f * difference * difference + spinSquared * d.z * d.z));
}

// Hamilton's equations for the superposed field: position rate dx and momentum rate dp at (x, p)
__device__ void fieldDerivatives(float3 x, float3 p, const float* holes, int holeCount, float3* dx, float3* dp)
{
	float3 rate = p;
	float3 force = make_float3(0.0f, 0.0f, 0.0f);
	for (int hole = 0; hole < holeCount; hole++) {
		const float* h = holes + holeStride * hole;
		float3 d = holeOffset(x, h);
		float m = h[3];
		float a = h[8] * m;
		float aa = a * a;
		float r = kerrSchildRadius(d, aa);
		float r2 = r * r;
		float w = r2 * r2 + aa * d.z * d.z;
		float f = 2.0f * m * r2 * r / w;
		float q = r2 + aa;
		float lx = (r * d.x + a * d.y) / q;
		float ly = (r * d.y - a * d.x) / q;
		float lz = d.z / r;
		float s = 1.0f + lx * p.x + ly * p.y + lz * p.z;
		rate.x -= f * s * lx;
		rate.y -= f * s * ly;
		rate.z -= f * s * lz;
		// Radius gradient: r (x_k r^2 + a^2 z delta_kz) / w
		float rx = r * d.x * r2 / w;
		float ry = r * d.y * r2 / w;
		float rz = r * (d.z * r2 + aa * d.z) / w;
		// f gradient: 2 m r^2 (3 r_k w - r (4 r^3 r_k + 2 a^2 z delta_kz)) / w^2
		float fScale = 2.0f * m * r2 / (w * w);
		float fx = fScale * (3.0f * rx * w - 4.0f * r * r2 * r * rx);
		float fy = fScale * (3.0f * ry * w - 4.0f * r * r2 * r * ry);
		float fz = fScale * (3.0f * rz * w - r * (4.0f * r2 * r * rz + 2.0f * aa * d.z));
		// grad(l) . p
		float planar = (d.x * p.x + d.y * p.y) / q;
		float twist = 2.0f * r * (lx * p.x + ly * p.y) / q;
		float lzSlope = p.z * d.z / r2;
		float gx = rx * planar + (r * p.x - a * p.y) / q - twist * rx - lzSlope * rx;
		float gy = ry * planar + (a * p.x + r * p.y) / q - twist * ry - lzSlope * ry;
		float gz = rz * planar - twist * rz + p.z / r - lzSlope * rz;
		float half = 0.5f * s * s;
		float3 g = make_float3(half * fx + f * s * gx, half * fy + f * s * gy, half * fz + f * s * gz);
		g = unstretchGradient(g, h);
		force.x += g.x;
		force.y += g.y;
		force.z += g.z;
	}
	*dx = rate;
	*dp = force;
}

// Scale a start direction n so p = mu n is null with p_t = -1: mu^2 (1 - sum f c^2) - 2 mu sum f c - (1 + sum f) = 0, c = l . n
__device__ float3 nullMomentum(float3 x, float3 n, const float* holes, int holeCount)
{
	float quadratic = 1.0f;
	float linear = 0.0f;
	float constant = 1.0f;
	for (int hole = 0; hole < holeCount; hole++) {
		const float* h = holes + holeStride * hole;
		float3 d = holeOffset(x, h);
		float m = h[3];
		float a = h[8] * m;
		float aa = a * a;
		float r = kerrSchildRadius(d, aa);
		float r2 = r * r;
		float f = 2.0f * m * r2 * r / (r2 * r2 + aa * d.z * d.z);
		float q = r2 + aa;
		float c = n.x * (r * d.x + a * d.y) / q + n.y * (r * d.y - a * d.x) / q + n.z * d.z / r;
		quadratic -= f * c * c;
		linear += f * c;
		constant += f;
	}
	float mu = (linear + sqrtf(linear * linear + quadratic * constant)) / quadratic;
	return make_float3(mu * n.x, mu * n.y, mu * n.z);
}

__device__ unsigned int hashCell(unsigned int seed, int column, int row)
{
	unsigned int h = seed * 0x9E3779B1u ^ (unsigned int)column * 0x85EBCA77u ^ (unsigned int)row * 0xC2B2AE3Du;
	h ^= h >> 15;
	h *= 0x2C1B3C6Du;
	h ^= h >> 12;
	h *= 0x297A2D39u;
	h ^= h >> 15;
	return h;
}

__device__ float cellValue(unsigned int seed, int column, int row)
{
	return (float)(hashCell(seed, column, row) & 0xFFFFFFu) / 16777215.0f;
}

__device__ int wrapIndex(int index, int period)
{
	int wrapped = index % period;
	if (wrapped < 0) {
		wrapped += period;
	}
	return wrapped;
}

// Smooth value noise in 0..1, periodic in the angular coordinate so the pattern closes around the disk
__device__ float valueNoise(float radial, float angular, int period, unsigned int seed)
{
	float radialCell = floorf(radial);
	float angularCell = floorf(angular);
	float fr = radial - radialCell;
	float fa = angular - angularCell;
	fr = fr * fr * (3.0f - 2.0f * fr);
	fa = fa * fa * (3.0f - 2.0f * fa);
	int r0 = (int)radialCell;
	int a0 = wrapIndex((int)angularCell, period);
	int a1 = wrapIndex((int)angularCell + 1, period);
	float bottom = cellValue(seed, a0, r0) * (1.0f - fa) + cellValue(seed, a1, r0) * fa;
	float top = cellValue(seed, a0, r0 + 1) * (1.0f - fa) + cellValue(seed, a1, r0 + 1) * fa;
	return bottom * (1.0f - fr) + top * fr;
}

__device__ float turbulenceFactor(float r, float comovingAngle, float amount, unsigned int seed, int octaves, float stretch)
{
	// An angular cell spans r * twoPi / cells of arc; a radial cell spans r / radialCells
	float radialCells = stretch * (float)turbulenceAngularCells / twoPi;
	float radial = logf(r) * radialCells;
	float angular = comovingAngle / twoPi * (float)turbulenceAngularCells;
	int period = turbulenceAngularCells;
	float sum = 0.0f;
	float weight = 0.5f;
	float total = 0.0f;
	for (int octave = 0; octave < octaves; octave++) {
		sum += weight * valueNoise(radial, angular, period, seed + (unsigned int)octave);
		total += weight;
		radial *= 2.0f;
		angular *= 2.0f;
		period *= 2;
		weight *= 0.5f;
	}
	// Centered on 1 so turbulence moves brightness around without changing the average much
	return fmaxf(0.0f, 1.0f + amount * (2.0f * sum / total - 1.0f) * 2.0f);
}

__device__ float3 blackbodyLookup(const float* table, int tableSize, float logMinimum, float logMaximum, float temperature)
{
	float position = (logf(temperature) - logMinimum) / (logMaximum - logMinimum) * (float)(tableSize - 1);
	position = fminf(fmaxf(position, 0.0f), (float)(tableSize - 1));
	int lower = min((int)position, tableSize - 2);
	float t = position - (float)lower;
	const float* a = table + 3 * lower;
	const float* b = a + 3;
	return make_float3(a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), a[2] + t * (b[2] - a[2]));
}

// Orbital phase, amplitude and phase rate at retarded time from the sheet's table, linearly interpolated
__device__ float3 waveAt(const float* sheet, int samples, float retarded)
{
	const float* table = sheet + sheetHeaderSize;
	float position = (retarded - sheet[sheetTableStart]) / sheet[sheetTableStep];
	position = fminf(fmaxf(position, 0.0f), (float)(samples - 1));
	int lower = min((int)position, samples - 2);
	float t = position - (float)lower;
	float phase = table[2 * lower] + t * (table[2 * lower + 2] - table[2 * lower]);
	float amplitude = table[2 * lower + 1] + t * (table[2 * lower + 3] - table[2 * lower + 1]);
	float rate = (table[2 * lower + 2] - table[2 * lower]) / sheet[sheetTableStep];
	return make_float3(phase, amplitude, rate);
}

// Sheet height z at (x, y) and its slope. The displacement is a two-armed outgoing spiral,
// waveHeight * amplitude * f(r) * cos(2 Phi(t - r) - 2 phi): f is (r / orbit radius)^2 inside the
// orbit, where the pattern forms, and (orbit radius / r)^p outside: p = 1 is the 1/r fall of a radiated
// wave, smaller p keeps far ripples taller so they stay visible, 0 is flat.
__device__ float sheetSurface(const float* sheet, int samples, float x, float y, float time, float* slopeX, float* slopeY)
{
	*slopeX = 0.0f;
	*slopeY = 0.0f;
	float r = sqrtf(x * x + y * y);
	if (r < 1.0e-6f || sheet[sheetWaveHeight] == 0.0f) {
		return sheet[sheetBaseZ];
	}
	float orbitRadius = sheet[sheetOrbitRadius];
	float falloff = powf(orbitRadius / r, sheet[sheetFalloff]);
	float falloffSlope = -sheet[sheetFalloff] * falloff / r;
	if (r < orbitRadius) {
		falloff = r * r / (orbitRadius * orbitRadius);
		falloffSlope = 2.0f * r / (orbitRadius * orbitRadius);
	}
	float3 wave = waveAt(sheet, samples, time - r);
	float scale = sheet[sheetWaveHeight] * wave.y;
	float argument = 2.0f * wave.x - 2.0f * atan2f(y, x);
	float c = cosf(argument);
	float s = sinf(argument);
	// d/dr includes the retarded time: d(2 Phi(t - r))/dr = -2 Phi'
	float alongRadius = scale * (falloffSlope * c + 2.0f * wave.z * falloff * s);
	float aroundAngle = 2.0f * scale * falloff * s;
	*slopeX = alongRadius * x / r - aroundAngle * y / (r * r);
	*slopeY = alongRadius * y / r + aroundAngle * x / (r * r);
	return sheet[sheetBaseZ] + scale * falloff * c;
}

// Signed height of a point above the sheet
__device__ float aboveSheet(const float* sheet, int samples, float3 p, float time)
{
	float slopeX;
	float slopeY;
	return p.z - sheetSurface(sheet, samples, p.x, p.y, time, &slopeX, &slopeY);
}

// Shaded sheet color at a surface point: fill or grid line, lit from the analytic normal
__device__ float3 sheetColor(const float* sheet, int samples, float3 p, float time)
{
	float slopeX;
	float slopeY;
	sheetSurface(sheet, samples, p.x, p.y, time, &slopeX, &slopeY);
	float normalLength = sqrtf(slopeX * slopeX + slopeY * slopeY + 1.0f);
	float lightLength = sqrtf(sheetLightX * sheetLightX + sheetLightY * sheetLightY + sheetLightZ * sheetLightZ);
	float facing = (-slopeX * sheetLightX - slopeY * sheetLightY + sheetLightZ) / (normalLength * lightLength);
	// Two-sided, so the sheet is lit when seen from below too
	float shade = sheetAmbient + (1.0f - sheetAmbient) * fabsf(facing);
	float spacing = sheet[sheetSpacing];
	float u = p.x / spacing;
	float v = p.y / spacing;
	float nearest = fminf(fabsf(u - rintf(u)), fabsf(v - rintf(v)));
	float edge = (nearest - 0.5f * sheetLineHalfWidth) / (0.5f * sheetLineHalfWidth);
	edge = fminf(fmaxf(edge, 0.0f), 1.0f);
	float line = 1.0f - edge * edge * (3.0f - 2.0f * edge);
	const float* fill = sheet + sheetFill;
	const float* stroke = sheet + sheetLine;
	return make_float3(
		shade * (fill[0] + line * (stroke[0] - fill[0])),
		shade * (fill[1] + line * (stroke[1] - fill[1])),
		shade * (fill[2] + line * (stroke[2] - fill[2])));
}

// Position in a mirrored tiling, in texels: even tiles run forward and odd tiles backward, so
// neighbouring tile edges always match
__device__ float mirroredTexel(float tileCoordinate, int size)
{
	float phase = tileCoordinate - 2.0f * floorf(tileCoordinate * 0.5f);
	if (phase > 1.0f) {
		phase = 2.0f - phase;
	}
	return fminf(fmaxf(phase * (float)size - 0.5f, 0.0f), (float)(size - 1));
}

// Bilinear lookup of an RGB image (row-major, height by width by 3) at tile coordinates (u, v)
__device__ float3 sampleMirrored(const float* image, int width, int height, float u, float v)
{
	float px = mirroredTexel(u, width);
	float py = mirroredTexel(v, height);
	int x0 = (int)px;
	int y0 = (int)py;
	int x1 = min(x0 + 1, width - 1);
	int y1 = min(y0 + 1, height - 1);
	float fx = px - (float)x0;
	float fy = py - (float)y0;
	const float* a = image + 3 * (y0 * width + x0);
	const float* b = image + 3 * (y0 * width + x1);
	const float* c = image + 3 * (y1 * width + x0);
	const float* d = image + 3 * (y1 * width + x1);
	float wa = (1.0f - fx) * (1.0f - fy);
	float wb = fx * (1.0f - fy);
	float wc = (1.0f - fx) * fy;
	float wd = fx * fy;
	return make_float3(
		wa * a[0] + wb * b[0] + wc * c[0] + wd * d[0],
		wa * a[1] + wb * b[1] + wc * c[1] + wd * d[1],
		wa * a[2] + wb * b[2] + wc * c[2] + wd * d[2]);
}

extern "C" __global__ void traceKerrSchild(
	const float* origins, int originStride,
	const float* directions, int count,
	float tolerance, int maxSteps, float escapeRadius,
	int diskEnabled, float diskInner, float diskOuter, float diskTemperature, float diskIntensity,
	float diskOpacity, float dopplerStrength, float rotationSign, float turbulence, unsigned int seed, float sceneTime,
	float opacityFalloff, float edgeSoftness, int turbulenceOctaves, float streakStretch,
	const float* diskTexture, int textureWidth, int textureHeight, int textureEnabled, float textureRepeats,
	const float* blackbodyTable, int tableSize, float tableLogMinimum, float tableLogMaximum,
	const float* holes, int holeCount,
	const float* sheet, int sheetSamples, float* sheetPoints, int recordSheet,
	unsigned char* outcomes, float* escapeDirections, int* stepCounts, float* diskColors, float* transmittances)
{
	int index = blockDim.x * blockIdx.x + threadIdx.x;
	if (index >= count) {
		return;
	}

	int originIndex = index * originStride;
	float3 x = make_float3(origins[originIndex], origins[originIndex + 1], origins[originIndex + 2]);
	float3 n = make_float3(directions[3 * index], directions[3 * index + 1], directions[3 * index + 2]);
	float length = sqrtf(n.x * n.x + n.y * n.y + n.z * n.z);
	n = make_float3(n.x / length, n.y / length, n.z / length);
	// Covariant spatial momentum along the start direction; p_t = -1 throughout
	float3 p = nullMomentum(x, n, holes, holeCount);

	float3 color = make_float3(0.0f, 0.0f, 0.0f);
	float transmittance = 1.0f;
	bool sheetRecorded = false;
	// The sheet table is indexed by retarded time relative to this frame (renderer.sheetArguments), so
	// show times far into a long inspiral keep full float precision
	const float sheetFrameTime = 0.0f;
	// The sheet only moves within this distance of its base height, so steps clear of that slab skip it
	float sheetSlab = 0.0f;
	if (sheetSamples > 0) {
		sheetSlab = sheet[sheetWaveHeight] * sheet[sheetAmplitudeLimit];
	}
	unsigned char outcome = outcomeStepLimit;
	int step = 0;
	for (step = 0; step < maxSteps; step++) {
		float r = sqrtf(x.x * x.x + x.y * x.y + x.z * x.z);
		if (r > escapeRadius && (x.x * p.x + x.y * p.y + x.z * p.z) > 0.0f) {
			outcome = outcomeEscaped;
			break;
		}
		// Each hole asks for steps scaled to its own mass; the nearest-in-that-sense hole sets the step
		bool captured = false;
		float dl = 3.0e38f;
		for (int hole = 0; hole < holeCount; hole++) {
			const float* h = holes + holeStride * hole;
			float3 d = holeOffset(x, h);
			float distance = sqrtf(d.x * d.x + d.y * d.y + d.z * d.z);
			// Outer horizon r+ = m (1 + sqrt(1 - chi^2)), in Kerr-Schild radius
			float a = h[8] * h[3];
			if (kerrSchildRadius(d, a * a) < h[3] * (1.0f + sqrtf(1.0f - h[8] * h[8]))) {
				captured = true;
			}
			dl = fminf(dl, distance * fminf(tolerance * (1.0f + distance / (stepScaleRadius * h[3])), maxStepFraction));
		}
		if (captured) {
			outcome = outcomeCaptured;
			break;
		}
		float3 previous = x;

		// Classic RK4 on (x, p)
		float3 k1x;
		float3 k1p;
		fieldDerivatives(x, p, holes, holeCount, &k1x, &k1p);
		float3 x2 = make_float3(x.x + 0.5f * dl * k1x.x, x.y + 0.5f * dl * k1x.y, x.z + 0.5f * dl * k1x.z);
		float3 p2 = make_float3(p.x + 0.5f * dl * k1p.x, p.y + 0.5f * dl * k1p.y, p.z + 0.5f * dl * k1p.z);
		float3 k2x;
		float3 k2p;
		fieldDerivatives(x2, p2, holes, holeCount, &k2x, &k2p);
		float3 x3 = make_float3(x.x + 0.5f * dl * k2x.x, x.y + 0.5f * dl * k2x.y, x.z + 0.5f * dl * k2x.z);
		float3 p3 = make_float3(p.x + 0.5f * dl * k2p.x, p.y + 0.5f * dl * k2p.y, p.z + 0.5f * dl * k2p.z);
		float3 k3x;
		float3 k3p;
		fieldDerivatives(x3, p3, holes, holeCount, &k3x, &k3p);
		float3 x4 = make_float3(x.x + dl * k3x.x, x.y + dl * k3x.y, x.z + dl * k3x.z);
		float3 p4 = make_float3(p.x + dl * k3p.x, p.y + dl * k3p.y, p.z + dl * k3p.z);
		float3 k4x;
		float3 k4p;
		fieldDerivatives(x4, p4, holes, holeCount, &k4x, &k4p);

		float sixth = dl / 6.0f;
		x.x += sixth * (k1x.x + 2.0f * k2x.x + 2.0f * k3x.x + k4x.x);
		x.y += sixth * (k1x.y + 2.0f * k2x.y + 2.0f * k3x.y + k4x.y);
		x.z += sixth * (k1x.z + 2.0f * k2x.z + 2.0f * k3x.z + k4x.z);
		p.x += sixth * (k1p.x + 2.0f * k2p.x + 2.0f * k3p.x + k4p.x);
		p.y += sixth * (k1p.y + 2.0f * k2p.y + 2.0f * k3p.y + k4p.y);
		p.z += sixth * (k1p.z + 2.0f * k2p.z + 2.0f * k3p.z + k4p.z);

		if (sheetSamples > 0) {
			float lowPrevious = previous.z - sheet[sheetBaseZ];
			float lowCurrent = x.z - sheet[sheetBaseZ];
			bool clearAbove = lowPrevious > sheetSlab && lowCurrent > sheetSlab;
			bool clearBelow = lowPrevious < -sheetSlab && lowCurrent < -sheetSlab;
			if (!clearAbove && !clearBelow) {
				float startHeight = aboveSheet(sheet, sheetSamples, previous, sheetFrameTime);
				float endHeight = aboveSheet(sheet, sheetSamples, x, sheetFrameTime);
				if ((startHeight > 0.0f && endHeight < 0.0f) || (startHeight < 0.0f && endHeight > 0.0f)) {
					// Bisect along the step's chord; steps near the sheet are nearly straight far from the holes
					float low = 0.0f;
					float high = 1.0f;
					for (int halving = 0; halving < sheetBisections; halving++) {
						float middle = 0.5f * (low + high);
						float3 probe = make_float3(previous.x + middle * (x.x - previous.x), previous.y + middle * (x.y - previous.y), previous.z + middle * (x.z - previous.z));
						float probeHeight = aboveSheet(sheet, sheetSamples, probe, sheetFrameTime);
						if ((probeHeight > 0.0f) == (startHeight > 0.0f)) {
							low = middle;
						} else {
							high = middle;
						}
					}
					float hit = 0.5f * (low + high);
					float3 point = make_float3(previous.x + hit * (x.x - previous.x), previous.y + hit * (x.y - previous.y), previous.z + hit * (x.z - previous.z));
					if (point.x * point.x + point.y * point.y <= sheet[sheetRadius] * sheet[sheetRadius]) {
						if (recordSheet && !sheetRecorded) {
							sheetPoints[3 * index] = point.x;
							sheetPoints[3 * index + 1] = point.y;
							sheetPoints[3 * index + 2] = point.z;
							sheetRecorded = true;
						}
						float3 shaded = sheetColor(sheet, sheetSamples, point, sheetFrameTime);
						float weight = transmittance * sheet[sheetOpacity];
						color.x += weight * shaded.x;
						color.y += weight * shaded.y;
						color.z += weight * shaded.z;
						transmittance *= 1.0f - sheet[sheetOpacity];
						if (transmittance < absorbedTransmittance) {
							outcome = outcomeAbsorbed;
							break;
						}
					}
				}
			}
		}

		// A strict sign change: a ray starting exactly in the plane (camera at elevation 0) has not crossed the disk
		bool crossed = (previous.z > 0.0f && x.z < 0.0f) || (previous.z < 0.0f && x.z > 0.0f);
		if (!diskEnabled || !crossed) {
			continue;
		}
		// The step crossed the disk plane; steps near the disk are under 0.1 M, so a straight-line crossing point is accurate
		float fraction = previous.z / (previous.z - x.z);
		float cx = previous.x + fraction * (x.x - previous.x);
		float cy = previous.y + fraction * (x.y - previous.y);
		float crossingRadius = sqrtf(cx * cx + cy * cy);
		if (crossingRadius < diskInner || crossingRadius > diskOuter) {
			continue;
		}

		// Photon angular momentum about +z per unit energy (p_t = -1), x p_y - y p_x, taken at the crossing:
		// conserved for one hole, and with two holes this includes the torque the pair applied. Time
		// reversal turns the traced momentum around, hence the minus sign. Near the disk x is small, so float is exact enough.
		float photonAngularMomentum = -(x.x * p.y - x.y * p.x);
		// Keplerian angular velocity (exact for Schwarzschild coordinate time) and the emitter-to-camera frequency ratio g
		float angularVelocity = rotationSign / sqrtf(crossingRadius * crossingRadius * crossingRadius);
		float gravitationalShift = sqrtf(1.0f - 2.0f / crossingRadius);
		float dopplerShift = sqrtf((1.0f - 3.0f / crossingRadius) / (1.0f - 2.0f / crossingRadius)) / (1.0f - angularVelocity * photonAngularMomentum);
		float shift = gravitationalShift * powf(dopplerShift, dopplerStrength);

		float innerRatio = diskInner / crossingRadius;
		float profile = powf(innerRatio, -temperatureExponent) * sqrtf(sqrtf(fmaxf(1.0f - sqrtf(innerRatio), 0.0f)));
		float temperatureShare = profile / peakProfile;
		float restTemperature = diskTemperature * temperatureShare;
		float seenTemperature = shift * restTemperature;
		// A blackbody seen at shifted temperature: color follows the shifted temperature, brightness its fourth power
		float relative = seenTemperature / diskTemperature;
		float intensity = diskIntensity * relative * relative * relative * relative;
		// Angle in the frame orbiting with the gas at this radius, so patterns on the disk shear as it turns
		float comovingAngle = atan2f(cy, cx) - fmodf(angularVelocity * sceneTime, twoPi);
		if (turbulence > 0.0f) {
			intensity *= turbulenceFactor(crossingRadius, comovingAngle, turbulence, seed, turbulenceOctaves, streakStretch);
		}
		// Cooler gas is clearer, and the outer band fades out with a smoothstep instead of ending
		float localOpacity = diskOpacity;
		if (opacityFalloff > 0.0f) {
			localOpacity *= powf(temperatureShare, opacityFalloff);
		}
		float softWidth = edgeSoftness * (diskOuter - diskInner);
		if (softWidth > 0.0f) {
			float fade = fminf((diskOuter - crossingRadius) / softWidth, 1.0f);
			localOpacity *= fade * fade * (3.0f - 2.0f * fade);
		}
		float3 emitted = blackbodyLookup(blackbodyTable, tableSize, tableLogMinimum, tableLogMaximum, seenTemperature);
		if (textureEnabled) {
			// Tiles keep the image's proportions at every radius: a tile spans 2 pi r / repeats of arc
			// and 2 pi / repeats * height / width in log radius
			float u = comovingAngle / twoPi * textureRepeats;
			float v = logf(crossingRadius / diskInner) * textureRepeats / twoPi * ((float)textureWidth / (float)textureHeight);
			float3 texel = sampleMirrored(diskTexture, textureWidth, textureHeight, u, v);
			emitted = make_float3(emitted.x * texel.x, emitted.y * texel.y, emitted.z * texel.z);
		}
		float weight = transmittance * localOpacity * intensity;
		color.x += weight * emitted.x;
		color.y += weight * emitted.y;
		color.z += weight * emitted.z;
		transmittance *= 1.0f - localOpacity;
		if (transmittance < absorbedTransmittance) {
			outcome = outcomeAbsorbed;
			break;
		}
	}

	if (recordSheet && !sheetRecorded) {
		sheetPoints[3 * index] = nanf("");
		sheetPoints[3 * index + 1] = nanf("");
		sheetPoints[3 * index + 2] = nanf("");
	}
	outcomes[index] = outcome;
	stepCounts[index] = step;
	// Far out p is the flat-space direction the light arrived from
	float speed = sqrtf(p.x * p.x + p.y * p.y + p.z * p.z);
	escapeDirections[3 * index] = p.x / speed;
	escapeDirections[3 * index + 1] = p.y / speed;
	escapeDirections[3 * index + 2] = p.z / speed;
	diskColors[3 * index] = color.x;
	diskColors[3 * index + 1] = color.y;
	diskColors[3 * index + 2] = color.z;
	transmittances[index] = transmittance;
}
