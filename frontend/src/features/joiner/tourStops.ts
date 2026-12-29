import type { Stop } from "../../components/Tour";

/** What a new joiner is shown on the first visit. */
export const joinerStops: Stop[] = [
  {
    title: "Welcome! Let us show you around",
    text: "This is your place for your first 90 days. It takes one minute, and you can stop any time.",
  },
  {
    at: "plan",
    title: "Your full plan is here",
    text: "Every step until Day 90, and which ones are not started, in progress or completed. You do not need to read it all now.",
  },
  {
    at: "today",
    title: "Start here every day",
    text: "These are your tasks for today. Open one, and its guide tells you what to do in simple steps.",
    ai: "If your manager or HR made the task themselves, AI writes the guide for you. Something not clear? Press “Ask a question” inside the task.",
  },
  {
    at: "meetings",
    title: "Your meetings",
    text: "Each one says when it is, where to go, what it is about and who planned it.",
  },
  {
    at: "overdue",
    title: "Then look at what is late",
    text: "Each late task says how to finish it. If someone else is holding it up, one button opens a message to them with the words already written. Read it, then send it.",
  },
  {
    at: "tab:/documents",
    title: "Resources",
    text: "Files, links and company guides that help you do your work. A red number means something new came.",
  },
  {
    at: "tab:/my-manager",
    title: "Your manager",
    text: "The person you report to. They give you work, check it and tell you how you are doing.",
  },
  {
    at: "tab:/my-buddy",
    title: "Your buddy",
    text: "A friendly colleague. Ask them the small things you do not want to ask your manager.",
  },
  {
    at: "tab:/my-hr",
    title: "HR",
    text: "The team that looks after people: salary, leave, documents and company rules. You can write to them in private.",
  },
  {
    at: "tab:/check-ins",
    title: "Check-ins",
    text: "A few short questions about how you feel. You answer them on days 7, 14, 30, 60 and 90. AI never reads what you write here.",
  },
  {
    at: "ask",
    title: "Stuck? Ask here",
    text: "Type your question in your own words. For example, “What should I complete this week?”",
    ai: "AI reads your plan and the company guides, answers in simple words, and gives you a button to open the right task.",
  },
  {
    title: "That is all you need",
    text: "Begin with the first task under Today. AI can make mistakes, so ask your manager about anything important. To see this again, press “Show me around”.",
  },
];
