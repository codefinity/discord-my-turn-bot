# Features of the BOT

This bot is a copy of the reading practice bot (`discord-reading-practice-bot`) with two changes asked for by the user:

- **No timer starts for each member.** Turns have no time of their own; only the session has a total time.
- **The moderator gives the turn to each member, one by one, by clicking Next.** Turns never change by themselves.

## 1. Open a session with /myturn
A member opens a session in a channel with the `/myturn` command. The session runs in that channel: a text channel, a voice channel's text chat or a thread. A channel has one session at a time; a second `/myturn` there is refused until the first ends. The command does not work in direct messages.
Before opening the popup, the bot checks that it can post in the channel (View Channel, Send Messages or Send Messages in Threads, Embed Links) and says which permissions it is missing if not.

Each session is for the members of one **voice channel**, where the group meets. Used in a voice channel's text chat, `/myturn` takes that voice channel. Used anywhere else, it takes the voice channel the moderator is in at that moment, and it is refused if the moderator is in none. The voice channel stays the same for the whole session, and the card shows it.

## 2. The member who opens it is the moderator
The member who used `/myturn` becomes the session's moderator. Only the moderator can use the moderator's buttons (Start session, Next, Pause, Close queue, Add time, Transfer moderator, End session). Everyone sees every button; anyone else who clicks a moderator's button gets a private refusal. The moderator can take a turn too.

## 3. Ask for the session's time
`/myturn` opens a popup that asks for the total time of the session: from 2 to 240 minutes, typed as minutes (`30`) or minutes and seconds (`1:30`). It is required. A wrong value is refused with a message that gives the range, and no session opens. The popup does not ask for a time for each member: turns are not timed.

When the popup is submitted, the bot posts the session's **card** in the channel. The session waits there, with its total time not yet counting down, while members join the queue.

## 4. Start the session
The moderator's blue **Start session** button starts the session: its total time starts counting down. **Nobody has the turn yet**: the moderator gives it with **Next** (feature 9). The first member in the queue is told at once that they're next (feature 10). The button is refused while nobody is in the queue. Once the session has started, the button gives way to **Next**.

A session its moderator doesn't start within **15 minutes** is cancelled, so that a forgotten session doesn't hold its channel. The card says when that will happen.

## 5. The card
The card is the session's only message. It shows the moderator, the voice channel, the session's time, whose turn it is, and the queue. Once the session has started, it shows the **session's time counting down**: a bar of 10 blue squares that shrinks, the time left and the time the session ends, redrawn every 5 seconds. There is no timer for the member whose turn it is.

The card stays the **last message in the channel**. When anyone else posts in the channel, the bot posts the card again below their message and deletes the old one, at most once every 2 seconds, so a busy channel doesn't hit Discord's rate limits.

What the bot has to tell members (that it's their turn, that they're next, that a member was skipped, that the queue was closed, that they are the new moderator) is the line of text above the card. The bot posts the card again to mention them, because editing a message doesn't notify anyone. When the card moves down because someone posted, the line stays, but nobody is mentioned again.

## 6. Join the queue
The **Join queue** button puts the member at the back of the queue, and tells them privately their place in it. Only members in the session's voice channel can join; anyone else is told, privately, which voice channel to join first. A member is in the queue at most once. The member whose turn it is may join again, for another turn after the others.

## 7. Leave the queue
The **Leave queue** button takes the member out of the queue. Everyone behind them moves up.

## 8. Close the queue
The moderator's **Close queue** button closes the queue, before or after the start: nobody else can join it, and that includes the member whose turn it is joining again. Members already in the queue keep their places and get their turns as usual, and they can still leave. On the card, **Join queue** is greyed out, the queue says it is closed, and the line above the card tells everyone. The button then reads **Reopen queue**, which lets members join again.

## 9. Next: the moderator gives the turn
Once the session has started, the card has the moderator's blue **Next** button in place of **Start session**. Each click:

- ends the turn of the member who has it, if anyone;
- skips the members first in the queue who aren't in the voice channel (feature 11);
- gives the turn to the first member left in the queue, and posts the card again with a line that mentions them ("it's your turn!").

The turn has **no time limit** and nothing ends it but the moderator's next click on **Next** (or the end of the session). There are no seconds between turns: the next turn starts at the click.

When nobody is left in the queue, **Next** ends the current turn and nobody has the turn; the line above the card says the queue is empty. The session goes on. When someone joins, the moderator clicks **Next** again. **Next** is refused when nobody has the turn and nobody is in the queue, and before the session starts. Only the moderator can click it, including the member whose turn it is.

## 10. Tell the member who is next
Once the session has started, the member first in the queue is told, with a mention on the card, that they're next ("you're next! Get ready."). This happens when the session starts, after each **Next**, when the member first in line leaves (the new first member is told), and when someone joins an empty queue. Each member is told once while they stay first in line. The member whose turn it is is not told they're next if they join the queue again while their turn goes on.

## 11. Members who aren't in the voice channel
Members keep their place in the queue if they leave the voice channel. But a member who isn't in the session's voice channel when **Next** comes to them is **skipped**: they leave the queue, the card says so, and the turn goes to the next member in the voice channel. They can join the queue again once they are back.

## 12. Pause and resume
Once the session has started, the moderator's **Pause** button pauses it: the session's countdown stops where it is. The card turns grey, says "paused", and shows the frozen time. The line above the card tells everyone.

The button then reads **Resume**. Resuming carries on from where the pause stopped the countdown: the session ends later by the length of the pause.

Turns aren't timed, so a pause doesn't affect them: the member whose turn it is keeps it, and the moderator can still click **Next**. Members can still join and leave the queue, and the moderator can still add time, close the queue, hand over or end the session.

A pause lasts at most **30 minutes**. Then the session resumes by itself, so that a forgotten pause doesn't hold the channel; the card says when. The moderator can pause again.

## 13. Transfer the moderator
The moderator's **Transfer moderator** button shows them, privately, a member picker. The member they choose becomes the moderator, and the old moderator loses the controls, **Next** included. The card announces the change, mentioning the new moderator. A bot, or someone no longer in the server, can't be chosen, and the moderator can't choose themselves.

## 14. Add time
The moderator's **Add time** button opens a popup that asks how many minutes to add (at least 1). The session ends that much later; before it starts, it will last that much longer. A session lasts at most **4 hours** in all, extensions included; the popup says how much can still be added.

## 15. End the session
The moderator's red **End session** button ends the session at once, with no confirmation; before the start, it cancels the session. The session also ends when its total time is up, whoever has the turn. The card then turns into a summary (why it ended, how many turns were taken, how long it lasted) and loses its buttons. If someone has posted below the card, the summary is posted at the bottom instead, and the card is deleted.

## 16. Records
The bot keeps a record of each session that started in its database: the channel, who opened it, the session's time (with any time added before the start), when it started and ended, and why it ended. A session cancelled before it started is not recorded. The bot does not record the queue, whose turns they were, or any message.

## What changed from the reading practice bot
- The popup asks only for the session's total time; there is no time for each member, and no timer for them on the card.
- **Start session** no longer starts the first turn 20 seconds later: nobody has the turn until the moderator clicks **Next**.
- **Next reader** (which the reader or the moderator could click) became **Next**, which only the moderator can click, and which gives the turn rather than only ending it.
- Removed, because they only made sense for timed turns: the 10 seconds between turns, the heads-up 20 seconds before a turn (replaced by "you're next" as soon as a member is first in line), the 5-minute wait before ending a session with an empty queue, ending a session whose closed queue has been read, and the rule that no turn starts with less than 30 seconds left.
- The `queue_empty` end reason and the `turn_seconds` column are gone; the table is `turn_sessions`.

## Decisions made without the user (change them if needed)
- The command is `/myturn`, and the bot is called My Turn, after the project's name. Its buttons' IDs start with `myturn:`, so it can run in the same server as the reading practice bot.
- **Start session** and **Next** are separate: starting begins the countdown, and the first **Next** gives the first turn. **Start session** is still refused while the queue is empty.
- **Next** with an empty queue ends the current turn instead of being refused, so the moderator can end the last turn. The session doesn't end because the queue is empty: it ends when its time is up or the moderator ends it.
- Only the moderator can click **Next**, even the member whose turn it is: there is no "I'm done" button for them.
- A pause stops only the session's countdown; the moderator can still give the turn during it, and "you're next" mentions still go out.
- The member first in line is told they're next as soon as they are, not a fixed time before their turn, since turns have no length.
- A session not started within 15 minutes is cancelled (`START_TIME_LIMIT`).
- The card moves back to the bottom of the channel after any message, at most once every 2 seconds (`REPOST_INTERVAL`). The bot reads no message's content to do so.
- The ranges: 2 to 240 minutes for a session, at most 4 hours in all, at least 1 minute added at a time.
- The "you're next" message is a mention on the card, not a direct message: direct messages fail for members who have turned them off.
- A closed queue can be reopened. Closing it keeps everyone already in it, and leaving still works.
- The moderator doesn't need to be in the voice channel, unless they take a turn.
- Anyone can use `/myturn`. Server admins can restrict it to some roles or channels in **Server Settings > Integrations**.

## Decisions taken with the user
- No timer starts for each member.
- The moderator must click **Next** to give the turn to each member, one by one.

Carried over from the reading practice bot:
- The moderator can pause the session and resume it.
- The moderator can close the queue, so that nobody else can join it.
- Members must be in the session's voice channel to join the queue.
- A member who left the voice channel keeps their place, but is skipped if they aren't back when their turn comes.

## Open questions
- If the bot restarts, every running session ends, and its last card stays in the channel as it was (its buttons say the session has ended). Should sessions survive a restart?
- Should the member whose turn it is be able to end their own turn (an "I'm done" button), leaving the moderator to give the next one?
- Should the session have a total time at all, or run until the moderator ends it?
