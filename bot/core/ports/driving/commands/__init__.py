"""Commands: driving ports for the use cases that change something.

A command changes the sessions or their history, and returns at most what the
caller needs to reply: JoinQueue returns the member's place in the queue,
NextTurn whose turn it is now, ExtendSession the session's new total time,
and AdvanceSession what members must be told.
"""
