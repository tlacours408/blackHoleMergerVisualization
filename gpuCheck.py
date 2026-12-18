import sys

import numpy

elementCount = 1000000
threadsPerBlock = 256

addSource = r'''
extern "C" __global__ void addArrays(const float* a, const float* b, float* out, int count) {
	int index = blockDim.x * blockIdx.x + threadIdx.x;
	if (index < count) {
		out[index] = a[index] + b[index];
	}
}
'''


def checkGpu():
	# Import inside the function so a missing CuPy reports as a GPU failure instead of crashing callers
	import cupy

	device = cupy.cuda.Device(0)
	properties = cupy.cuda.runtime.getDeviceProperties(0)
	deviceName = properties['name'].decode('utf-8')
	capability = device.compute_capability
	totalMemoryMib = properties['totalGlobalMem'] // (1024 * 1024)

	addKernel = cupy.RawKernel(addSource, 'addArrays')
	generator = numpy.random.default_rng(1)
	hostA = generator.random(elementCount, dtype=numpy.float32)
	hostB = generator.random(elementCount, dtype=numpy.float32)
	deviceA = cupy.asarray(hostA)
	deviceB = cupy.asarray(hostB)
	deviceOut = cupy.empty(elementCount, dtype=cupy.float32)
	blockCount = (elementCount + threadsPerBlock - 1) // threadsPerBlock
	addKernel((blockCount,), (threadsPerBlock,), (deviceA, deviceB, deviceOut, numpy.int32(elementCount)))
	cupy.cuda.Device(0).synchronize()

	mismatchCount = int(numpy.count_nonzero(cupy.asnumpy(deviceOut) != hostA + hostB))

	return {
		'deviceName': deviceName,
		'computeCapability': capability[:-1] + '.' + capability[-1:],
		'totalMemoryMib': totalMemoryMib,
		'elementCount': elementCount,
		'mismatchCount': mismatchCount
	}


def main():
	try:
		result = checkGpu()
	except Exception as error:
		print('FAILURE: GPU check could not run: ' + type(error).__name__ + ': ' + str(error))
		return 1

	print('Device: ' + result['deviceName'])
	print('Compute capability: ' + result['computeCapability'])
	print('Total memory: ' + str(result['totalMemoryMib']) + ' MiB')
	print('Kernel test: ' + str(result['elementCount']) + ' additions, ' + str(result['mismatchCount']) + ' mismatches against NumPy')

	if result['mismatchCount'] != 0:
		print('FAILURE: GPU addition does not match NumPy.')
		return 1

	print('SUCCESS: GPU kernel compiled and matched NumPy exactly.')
	return 0


if __name__ == '__main__':
	sys.exit(main())
