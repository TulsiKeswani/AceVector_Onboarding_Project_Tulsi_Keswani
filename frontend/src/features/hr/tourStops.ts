import type { Stop } from "../../components/Tour";

/** What HR is shown on the first visit. */
export const hrStops: Stop[] = [
  {
    title: "Welcome! Let us show you around",
    text: "This is where you follow every new joiner for their first 90 days. It takes two minutes, and you can stop any time.",
  },
  {
    at: "brief",
    title: "Start with this brief",
    text: "The few things that matter most today, across everyone. A red dot means it is urgent.",
    ai: "AI writes these lines from today’s records, and each one is checked against them. Press “Based on” to see the facts, and “Refresh” to check for anything new.",
  },
  {
    at: "numbers",
    title: "Four numbers to watch",
    text: "Press a number to see who or what is behind it.",
  },
  {
    at: "needs",
    title: "What to do next",
    text: "“Needs you” shows the 3 most urgent things. Each row opens the place where you can finish it. The complete list is on the To do page.",
  },
  {
    at: "feelings",
    title: "How joiners feel",
    text: "The average score from check-ins. Press “See reasons” for what may be behind it. You never see anyone’s answers here.",
  },
  {
    at: "stages",
    title: "Where people are",
    text: "Press a stage to see who is in it and who should have moved on by now.",
  },
  {
    at: "customize",
    title: "Make this page yours",
    text: "Press “Customize” to choose which cards and numbers you see. You can add “Next 7 days”, for example.",
  },
  {
    at: "tab:/hr/departments",
    title: "Departments",
    text: "Which departments are behind, why, and who can move the work forward.",
  },
  {
    at: "tab:/hr/candidates",
    title: "Candidates",
    text: "Open a person to see their whole plan. “Overdue and compliance” says why each step is late and what to do, often with a message ready to send.",
    ai: "To write about all late steps together, press “Draft escalation”, then “Write a draft for me”. AI writes the message to whoever is holding up the work. It is sent only after you approve it.",
  },
  {
    at: "tab:/hr/to-do",
    title: "To do",
    text: "All of your work in one place. “Messages to send” has one card for each person, and nothing goes out until you approve it. “HR’s own tasks” are people who need you, and steps you or IT must finish. “Sent” shows what was read and resolved. Confidential messages are marked, and the manager never sees them.",
    ai: "Press “Edit”, then “Write with AI”, to change the words of a message about late steps. AI never reads confidential messages or check-ins.",
  },
  {
    at: "tab:/hr/templates",
    title: "Templates",
    text: "The 90-day plan of each role. Company documents, such as policies, are here too.",
    ai: "Open a role and press “Suggest steps”. AI gives ideas that suit the role, and only the ones you choose are added.",
  },
  {
    at: "ask",
    title: "Ask a question",
    text: "Type it in your own words, from any page. For example, “Who is waiting on IT?”",
    ai: "AI answers from your live records, shows the facts it used, and gives you a button to open each person it mentions.",
  },
  {
    at: "add",
    title: "Add a new joiner",
    text: "Choose their role, manager and buddy. Their 90-day plan is made from the template of that role.",
  },
  {
    title: "AI helps, you decide",
    text: "AI never sends, approves or changes anything by itself. If it is not available, you get a basic version from the same records, and it says so. To see this again, press “Show me around”.",
  },
];
