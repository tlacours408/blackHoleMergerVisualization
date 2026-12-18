"""Sum active work time from a Claude Code session log between two timestamps.

Usage: python tools/sessionTime.py <session.jsonl> <startIso> <endIso>

Agent time: each user prompt to the last log entry of that turn, minus time
spent waiting on question dialogs. User time: time question dialogs were open.
Gaps between turns (idle time between commands) are not counted.
"""
import json
import sys
from datetime import datetime


def parseTime(text):
	return datetime.fromisoformat(text.replace('Z', '+00:00'))


def isPrompt(entry):
	if entry['type'] != 'user':
		return False
	content = entry.get('message', {}).get('content')
	if isinstance(content, str):
		return True
	# Tool results are also stored as user entries; only text blocks are real prompts
	return isinstance(content, list) and len(content) > 0 and content[0].get('type') == 'text'


def isQuestion(entry):
	if entry['type'] != 'assistant':
		return False
	content = entry.get('message', {}).get('content')
	if not isinstance(content, list):
		return False
	for block in content:
		if isinstance(block, dict) and block.get('name') == 'AskUserQuestion':
			return True
	return False


def loadEntries(logPath, startIso, endIso):
	entries = []
	with open(logPath, encoding='utf-8') as logFile:
		for line in logFile:
			try:
				entry = json.loads(line)
			except ValueError:
				continue
			stamp = entry.get('timestamp')
			if not stamp or entry.get('type') not in ('user', 'assistant'):
				continue
			if startIso <= stamp < endIso:
				entries.append(entry)
	return entries


def sumTimes(entries):
	agentSeconds = 0.0
	userSeconds = 0.0
	turnStart = None
	previous = None
	questionOpen = None
	for entry in entries:
		stamp = parseTime(entry['timestamp'])
		if isPrompt(entry):
			if turnStart is not None:
				agentSeconds += (previous - turnStart).total_seconds()
			turnStart = stamp
		if questionOpen is not None:
			userSeconds += (stamp - questionOpen).total_seconds()
			questionOpen = None
		if isQuestion(entry):
			questionOpen = stamp
		previous = stamp
	if turnStart is not None:
		agentSeconds += (previous - turnStart).total_seconds()
	return agentSeconds - userSeconds, userSeconds


def main():
	if len(sys.argv) != 4:
		print('FAILURE: usage: python tools/sessionTime.py <session.jsonl> <startIso> <endIso>')
		return 1
	entries = loadEntries(sys.argv[1], sys.argv[2], sys.argv[3])
	if len(entries) == 0:
		print('FAILURE: no log entries between ' + sys.argv[2] + ' and ' + sys.argv[3])
		return 1
	agentSeconds, userSeconds = sumTimes(entries)
	print('Agent work: ' + str(round(agentSeconds / 60, 1)) + ' min')
	print('User answering questions: ' + str(round(userSeconds / 60, 1)) + ' min')
	print('SUCCESS: summed ' + str(len(entries)) + ' log entries.')
	return 0


if __name__ == '__main__':
	sys.exit(main())
