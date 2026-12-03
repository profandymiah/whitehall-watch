/**
 * Whitehall Watch: email triggers + reliable live checks
 * -------------------------------------------------------
 * Runs in YOUR Google account (script.google.com). Every 5 minutes it:
 *   1. looks for unread emails FROM YOUR OWN ADDRESS whose subject matches
 *      a command below, runs that update on GitHub, then labels the email
 *   2. asks GitHub to run the live watcher (fixing GitHub's throttled
 *      5-minute schedule), during the hours Parliament usually sits
 *
 * Subject commands (case-insensitive, anywhere in the subject):
 *   "Whitehall Watch: refresh"  -> full data refresh and republish
 *   "Whitehall Watch: live"     -> check for live announcements now
 *
 * SETUP (once):
 *   a) Create a GitHub fine-grained token: github.com/settings/personal-access-tokens
 *      Repository access: only profandymiah/whitehall-watch
 *      Permissions: Contents = Read and write (needed for repository dispatch)
 *   b) In this script: Project Settings (cog) > Script properties > Add:
 *        GITHUB_TOKEN = <your token>
 *   c) Run "setup" once from the editor and approve the Gmail permission prompt.
 */

const REPO = 'profandymiah/whitehall-watch';
const COMMANDS = [
  { match: /whitehall watch:\s*refresh/i, event: 'refresh', label: 'refresh' },
  { match: /whitehall watch:\s*live/i,    event: 'live',    label: 'live check' },
];
const DONE_LABEL = 'Whitehall Watch/done';
// Live checks: weekdays, 08:00-23:00 UK time (when Parliament usually sits)
const LIVE_DAYS = [1, 2, 3, 4, 5];
const LIVE_FROM = 8, LIVE_TO = 23;

function setup() {
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('tick').timeBased().everyMinutes(5).create();
  GmailApp.getUserLabelByName(DONE_LABEL) || GmailApp.createLabel(DONE_LABEL);
  tick();
}

function tick() {
  checkEmail_();
  liveCheck_();
}

function checkEmail_() {
  const me = Session.getActiveUser().getEmail();
  const label = GmailApp.getUserLabelByName(DONE_LABEL) || GmailApp.createLabel(DONE_LABEL);
  const threads = GmailApp.search(`from:${me} is:unread subject:"Whitehall Watch" newer_than:2d -label:"${DONE_LABEL}"`, 0, 20);
  threads.forEach(thread => {
    thread.getMessages().forEach(msg => {
      if (!msg.isUnread()) return;
      const fromMe = msg.getFrom().toLowerCase().indexOf(me.toLowerCase()) !== -1;
      const cmd = COMMANDS.find(c => c.match.test(msg.getSubject()));
      if (!fromMe || !cmd) return;
      const ok = dispatch_(cmd.event, { subject: msg.getSubject(), from: 'email' });
      msg.markRead();
      thread.addLabel(label);
      console.log(`${cmd.label}: ${ok ? 'started' : 'FAILED'} (${msg.getSubject()})`);
    });
  });
}

function liveCheck_() {
  const now = new Date();
  const day = Number(Utilities.formatDate(now, 'Europe/London', 'u')); // 1 = Mon
  const hour = Number(Utilities.formatDate(now, 'Europe/London', 'H'));
  if (LIVE_DAYS.indexOf(day) === -1 || hour < LIVE_FROM || hour >= LIVE_TO) return;
  dispatch_('live', { from: 'timer' });
}

function dispatch_(eventType, payload) {
  const token = PropertiesService.getScriptProperties().getProperty('GITHUB_TOKEN');
  if (!token) throw new Error('Add GITHUB_TOKEN in Project Settings > Script properties');
  const res = UrlFetchApp.fetch(`https://api.github.com/repos/${REPO}/dispatches`, {
    method: 'post',
    contentType: 'application/json',
    headers: { Authorization: 'Bearer ' + token, Accept: 'application/vnd.github+json' },
    payload: JSON.stringify({ event_type: eventType, client_payload: payload || {} }),
    muteHttpExceptions: true,
  });
  const code = res.getResponseCode();
  if (code !== 204) console.error(`GitHub dispatch ${eventType} failed: ${code} ${res.getContentText()}`);
  return code === 204;
}
