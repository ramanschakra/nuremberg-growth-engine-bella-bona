// Every word on the page, in both languages. {city} and the like are filled in by the page.
const eurDe = n => n.toLocaleString("de-DE", {minimumFractionDigits: n % 1 ? 2 : 0, maximumFractionDigits: 2}) + "\u00a0€";  // the sign never drops to a line of its own
const eurEn = n => "€" + n.toLocaleString("en-GB", {minimumFractionDigits: n % 1 ? 2 : 0, maximumFractionDigits: 2});
const range = ([a, b], word) => a === b ? `${a}` : `${a} ${word} ${b}`;
const join = (a, word) => a.length < 2 ? a.join("") : a.slice(0, -1).join(", ") + ` ${word} ` + a.at(-1);

const dayDe = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag"], dayEn = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"];
const onDe = ["montags", "dienstags", "mittwochs", "donnerstags", "freitags"], onEn = dayEn.map(d => d + "s");
const mealsEn = r => `${range(r, "to")} ${r[0] === 1 && r[1] === 1 ? "meal" : "meals"}`;
const cap = s => s[0].toUpperCase() + s.slice(1);
const span = p => [Math.min(...p.perDay.map(d => d.meals[0])), Math.max(...p.perDay.map(d => d.meals[1]))];
const even = p => new Set(p.perDay.map(d => d.people)).size === 1;

export const texts = {
  de: {
    title: "Lunch-Planer fürs Büro", eur: eurDe, range: r => range(r, "bis"), money: r => r[0] === r[1] ? eurDe(r[0]) : `${eurDe(r[0]).replace("\u00a0€", "")} bis ${eurDe(r[1])}`, join: a => join(a, "und"),
    days: dayDe, short: ["Mo", "Di", "Mi", "Do", "Fr"], on: onDe, other: "English", otherLabel: "Switch to English",
    note: "Prototyp aus einer Bewerbung, kein Angebot von Bella&Bona. Bitte nur erfundene Angaben eintragen, zum Beispiel kim@nordlicht.example.",
    h1: "An welchen Tagen lohnt sich Team‑Lunch bei euch?",
    lead: "Tragt ein, wie viele Leute an welchem Tag in eurem Büro in {city} sind. Ihr seht sofort, welche Tage sich eignen, mit wie vielen Essen ihr rechnen könnt und was es kostet.",
    skip: "Lieber direkt einen Test-Lunch anfragen",
    planner: {
      h: "Wer ist wann da?", example: "Das ist ein Beispiel. Ändert die Zahlen, dann ist es euer Plan.", yours: "Euer Plan",
      people: "Leute im Büro am {day}", choose: "{day} als Lunch-Tag", lunchDay: "Lunch-Tag", best: "Beste Tage vorschlagen", dot: n => n === 1 ? "Ein Punkt ist eine Person." : `Ein Punkt sind ${n} Personen.`, dotEats: "Farbig: isst vermutlich mit.",
      share: "Wie viele bestellen mit?", shareNote: (a, b) => `Etwa ${a} bis ${b} % der Anwesenden. Das ist eine Annahme, kein Erfahrungswert von Bella&Bona. Ein Testlauf zeigt die echte Zahl.`,
      subsidy: "Was gibt das Unternehmen pro Essen dazu?", none: "nichts",
    },
    result: {
      none: "Wählt mindestens einen Tag, an dem jemand im Büro ist.", h: p => `${cap(join(p.perDay.map(d => onDe[d.day]), "und"))}`, sub: "Bei zwei Wochen Testlauf:",
      meals: "Essen insgesamt", perDay: "Essen pro Lunch-Tag", company: "zahlt das Unternehmen", employee: "zahlt jede Person pro Essen",
      fees: "Bei Essenspreisen von {price}. Eine mögliche Servicegebühr kommt dazu.",
      quiet: (d, r) => `Am ${dayDe[d]} wären es nur etwa ${range(r, "bis")} Essen.`,
      tax: "Fragen zur Steuer? Bella&Bona erklärt den Essenszuschuss auf einer eigenen Seite.", next: "Vorschlag fürs Unternehmen erstellen",
    },
    form: {
      h: "Und jetzt noch ein Ja von oben", p: "Aus euren Zahlen wird eine Seite, die ihr intern weitergeben könnt. Kostenlos und auch mit einem anderen Anbieter nutzbar.",
      convince: "Wen müsst ihr überzeugen?", name: "Name", company: "Unternehmen", email: "Berufliche E-Mail", role: "Rolle", headcount: "Mitarbeitende an diesem Standort", pick: "Bitte wählen",
      lunch: "Ja, wir möchten einen kostenlosen Test-Lunch. Meldet euch dazu per E-Mail bei mir.", call: "Die KI-Assistentin von Bella&Bona darf mich dazu auch anrufen. Das kann ich jederzeit zurücknehmen.", now: "Wie läuft das Mittagessen bisher?",
      lunchHelp: "Sobald ihr das ankreuzt, zählt es als Anfrage. In diesem Prototyp meldet sich trotzdem niemand.",
      callHelp: "Ganz freiwillig, der Vorschlag kommt auch ohne. Im Prototyp wird niemand angerufen. Das Gespräch wird nur am Computer nachgespielt.",
      send: "Vorschlag öffnen", sending: "Wird gespeichert …",
      privacy: "Was mit den Angaben passiert",
      privacyText: "Verantwortlich ist {name} ({email}). Die Seite ist ein Prototyp für eine Bewerbung. Gespeichert werden eure Angaben, der Plan, die Zustimmungen mit Uhrzeit und, falls der Link sie enthält, die Anzeige, über die ihr gekommen seid. Sie landen in einer nicht öffentlichen Google-Tabelle, damit ihr den Vorschlag bekommt und die Anfrage bearbeitet werden kann (Art. 6 Abs. 1 b und f DSGVO, bei den Häkchen Art. 6 Abs. 1 a). Erfundene Testeinträge mit Häkchen für den Anruf kommen auch auf den Computer von {name}. Gegen Missbrauch wird die IP-Adresse kurz im Arbeitsspeicher gehalten. Die Seite läuft bei Vercel. Vercel und Google können Daten auch in den USA verarbeiten. Es gibt keine Cookies und keine Werbemails. Alles wird gelöscht, wenn das Bewerbungsverfahren endet, oder früher, wenn ihr eine E-Mail schreibt. So könnt ihr auch Auskunft verlangen, etwas berichtigen lassen oder eine Zustimmung zurücknehmen. Beschweren könnt ihr euch bei einer Datenschutzbehörde.",
      errors: {name: "Bitte tragt einen Namen ein.", company: "Bitte tragt ein Unternehmen ein.", email: "Bitte prüft die E-Mail-Adresse, zum Beispiel kim@nordlicht.example.", role: "Bitte wählt eine Rolle.", headcount: "Bitte tragt eine ganze Zahl ab 1 ein.", convince: "Bitte wählt, wen ihr überzeugen müsst.", lunch_now: "Bitte wählt eine Antwort.", plan: "Bitte prüft die Zahlen im Planer."},
      failed: "Wir können nicht bestätigen, dass gespeichert wurde. Euer Plan ist noch da. Versucht es noch einmal oder öffnet den Vorschlag ohne Speichern.", busy: "Gerade kommen sehr viele Anfragen an. Euer Plan ist noch da. Versucht es später noch einmal oder öffnet den Vorschlag ohne Speichern.", anyway: "Ohne Speichern öffnen",
    },
    done: {
      saved: "Gespeichert. Hier ist euer Vorschlag.", savedLunch: "Gespeichert. Hier ist euer Vorschlag, und die Anfrage für den Test-Lunch ist notiert. In diesem Prototyp meldet sich niemand bei euch.", unsaved: "Hier ist euer Vorschlag. Das Speichern wurde nicht bestätigt.", changed: "Ihr habt den Plan geändert. Klickt noch einmal auf „Vorschlag öffnen“, um den neuen Stand zu speichern.",
      lunchOnly: "Die Anfrage für den Test-Lunch ist notiert. In diesem Prototyp meldet sich niemand bei euch. Tragt oben eure Zahlen ein, wenn ihr auch einen Vorschlag möchtet.", noPlan: "Gespeichert. Tragt oben eure Zahlen ein, dann entsteht hier euer Vorschlag.",
      print: "Drucken oder als PDF sichern", copy: "Text kopieren", copied: "Kopiert", copyFailed: "Kopieren geht hier nicht. Bitte den Text markieren.",
    },
    proposal(p, who) {
      const same = even(p), one = p.perDay[0].people === 1, people = same ? `${cap(join(p.perDay.map(d => onDe[d.day]), "und"))} ${one ? "ist" : "sind"} bei uns ${p.perDay.length > 1 ? "jeweils " : ""}${one ? "eine Person" : `etwa ${p.perDay[0].people} Leute`} im Büro.` : `${cap(join(p.perDay.map((d, i) => `${onDe[d.day]} ${i ? "" : "sind bei uns "}etwa ${d.people}`), "und"))} ${p.perDay.at(-1).people === 1 ? "Person" : "Leute"} im Büro.`;
      const plan = `An ${p.perDay.length > 1 ? "diesen Tagen" : "diesem Tag"} möchte ich zwei Wochen lang Mittagessen liefern lassen. Jede Person bestellt selbst, was sie essen möchte. Ich rechne mit ${range(span(p), "bis")} Essen pro Tag, wenn ${p.range[0]} bis ${p.range[1]} % der Anwesenden mitmachen.`;
      const cost = p.subsidy ? `Bei ${eurDe(p.subsidy)} Zuschuss pro Essen kostet uns der Test ${this.money(p.cost)}, zuzüglich einer möglichen Servicegebühr. Den Rest von ${this.money(p.employee)} pro Essen zahlen die Mitarbeitenden selbst.` : `Ein Zuschuss ist nicht geplant. Die Mitarbeitenden zahlen ihr Essen von ${this.money(p.employee)} selbst, für uns käme eventuell eine Servicegebühr dazu.`;
      const end = "Danach entscheiden wir anhand von zwei Fragen: Wie viele haben bestellt? Und wie viele möchten weitermachen?";
      const blocks = {management: [people + " " + plan, cost, end], finance: [cost, people + " " + plan, end + " Mehr als den Test sagen wir vorher nicht zu."], hr: [people + " Beim gemeinsamen Mittagessen kämen auch Teams zusammen, die sich sonst wenig sehen.", plan, cost, end]};
      return {title: {management: "Vorschlag: zwei Wochen Team-Lunch testen", finance: p.subsidy ? `Vorschlag: Team-Lunch testen für ${this.money(p.cost)}` : "Vorschlag: Team-Lunch testen, ohne Zuschuss", hr: "Vorschlag: zwei Wochen gemeinsam zu Mittag essen"}[who], paragraphs: blocks[who]};
    },
    table: {day: "Tag", people: "Im Büro", meals: "Essen", askH: "Vor dem Start mit dem Anbieter klären", ask: ["Wird an unsere Adresse geliefert, und ab wann?", "Gibt es eine Mindestmenge pro Lieferung?", "Welche Gebühren kommen zum Essenspreis dazu?", "Können wir nach dem Test einfach aufhören, ohne Vertragsbindung?", "Wie werden Allergien und besondere Ernährung berücksichtigt?"], owner: "Ansprechperson", date: "Stand", assumption: "Die Zahl der Essen ist eine Schätzung. Angenommene Essenspreise: {price}."},
  },
  en: {
    title: "Office lunch planner", eur: eurEn, range: r => range(r, "to"), money: r => r[0] === r[1] ? eurEn(r[0]) : `${eurEn(r[0])} to ${eurEn(r[1])}`, join: a => join(a, "and"),
    days: dayEn, short: ["Mon", "Tue", "Wed", "Thu", "Fri"], on: onEn, other: "Deutsch", otherLabel: "Auf Deutsch wechseln",
    note: "Prototype from a job application, not an offer by Bella&Bona. Please enter invented details only, for example kim@nordlicht.example.",
    h1: "Which days are worth a team lunch at your office?",
    lead: "Enter how many people are in your {city} office on each day. You'll see straight away which days suit you, how many meals to expect and what it costs.",
    skip: "Or ask for a test lunch right away",
    planner: {
      h: "Who's in on which day?", example: "This is an example. Change the numbers to make it your plan.", yours: "Your plan",
      people: "People in the office on {day}", choose: "{day} as a lunch day", lunchDay: "Lunch day", best: "Suggest the best days", dot: n => n === 1 ? "One dot is one person." : `One dot is ${n} people.`, dotEats: "Coloured: probably eating.",
      share: "How many will order?", shareNote: (a, b) => `About ${a} to ${b}% of the people in. This is an assumption, not a Bella&Bona figure. A trial shows the real number.`,
      subsidy: "What does the company add per meal?", none: "nothing",
    },
    result: {
      none: "Choose at least one day when someone is in the office.", h: p => join(p.perDay.map(d => onEn[d.day]), "and"), sub: "In a two-week trial:",
      meals: "meals in total", perDay: "meals per lunch day", company: "paid by the company", employee: "paid by each person per meal",
      fees: "Based on meal prices of {price}. A service fee may be added.",
      quiet: (d, r) => `${dayEn[d]} would only bring about ${mealsEn(r)}.`,
      tax: "Questions about tax? Bella&Bona explains meal allowances on a page of its own.", next: "Create a proposal for your company",
    },
    form: {
      h: "Now get a yes from above", p: "We turn your numbers into one page you can pass on at work. It's free, and it works with any other provider too.",
      convince: "Who do you need to convince?", name: "Name", company: "Company", email: "Work email", role: "Role", headcount: "Employees at this location", pick: "Please choose",
      lunch: "Yes, we'd like a free test lunch. Please email me about it.", call: "Bella&Bona's AI assistant may also call me about it. I can withdraw this at any time.", now: "How does lunch work at the moment?",
      lunchHelp: "Ticking this makes it a request. In this prototype, nobody will contact you even so.", callHelp: "Entirely optional, you get the proposal either way. In this prototype nobody is phoned. The call is only acted out on a computer.",
      send: "Open the proposal", sending: "Saving …", privacy: "What happens with these details",
      privacyText: "{name} ({email}) is responsible for this page. It is a prototype for a job application. It saves your details, the plan, what you agreed to and when, and the ad that brought you here if the link names it. They go into a private Google Sheet, so that you get the proposal and the request can be handled (Art. 6(1)(b) and (f) GDPR, and Art. 6(1)(a) for the tick boxes). Invented test entries that ticked the call also go to {name}'s computer. To prevent abuse, the IP address is held in memory for a short time. The page runs on Vercel. Vercel and Google may also process data in the USA. There are no cookies and no marketing emails. Everything is deleted when the application process ends, or sooner if you send an email. You can also use it to ask for a copy, have something corrected or withdraw a permission. You can complain to a data protection authority.",
      errors: {name: "Please enter a name.", company: "Please enter a company.", email: "Please check the email address, for example kim@nordlicht.example.", role: "Please choose a role.", headcount: "Please enter a whole number from 1.", convince: "Please choose who you need to convince.", lunch_now: "Please choose an answer.", plan: "Please check the numbers in the planner."},
      failed: "We couldn't confirm that this was saved. Your plan is still here. Try again, or open the proposal without saving.", busy: "A lot of requests are coming in right now. Your plan is still here. Try again later, or open the proposal without saving.", anyway: "Open without saving",
    },
    done: {
      saved: "Saved. Here's your proposal.", savedLunch: "Saved. Here's your proposal, and your test lunch request is noted. In this prototype, nobody will contact you.", unsaved: "Here's your proposal. Saving was not confirmed.", changed: "You changed the plan. Click “Open the proposal” again to save the new version.",
      lunchOnly: "Your test lunch request is noted. In this prototype, nobody will contact you. Enter your numbers above if you'd like a proposal too.", noPlan: "Saved. Enter your numbers above and your proposal will appear here.",
      print: "Print or save as PDF", copy: "Copy text", copied: "Copied", copyFailed: "Copying doesn't work here. Please select the text.",
    },
    proposal(p, who) {
      const same = even(p), people = same ? `On ${join(p.perDay.map(d => onEn[d.day]), "and")}, ${p.perDay[0].people === 1 ? "one person is" : `about ${p.perDay[0].people} people are`} in the office${p.perDay.length > 1 ? " each day" : ""}.` : `We have ${join(p.perDay.map(d => `${d.people === 1 ? "one person" : `about ${d.people} people`} in on ${onEn[d.day]}`), "and")}.`;
      const plan = `I'd like to have lunch delivered on ${p.perDay.length > 1 ? "these days" : "this day"} for two weeks. Everyone orders what they want to eat. I expect ${mealsEn(span(p))} per day if ${p.range[0]} to ${p.range[1]}% of the people in the office join.`;
      const cost = p.subsidy ? `With ${eurEn(p.subsidy)} from us per meal, the trial costs ${this.money(p.cost)}, plus a possible service fee. Employees pay the remaining ${this.money(p.employee)} per meal themselves.` : `No company contribution is planned. Employees pay ${this.money(p.employee)} per meal themselves. We might have to pay a service fee.`;
      const end = "Afterwards we decide based on two questions: How many people ordered? And how many want to continue?";
      const blocks = {management: [people + " " + plan, cost, end], finance: [cost, people + " " + plan, end + " Until then we commit to nothing beyond the trial."], hr: [people + " A shared lunch would be a regular occasion for teams that otherwise rarely meet.", plan, cost, end]};
      return {title: {management: "Proposal: try team lunch for two weeks", finance: p.subsidy ? `Proposal: try team lunch for ${this.money(p.cost)}` : "Proposal: try team lunch without a company contribution", hr: "Proposal: eat lunch together for two weeks"}[who], paragraphs: blocks[who]};
    },
    table: {day: "Day", people: "In the office", meals: "Meals", askH: "To settle with the provider before starting", ask: ["Do you deliver to our address, and from when?", "Is there a minimum per delivery?", "Which fees come on top of the meal price?", "Can we stop after the trial without a contract?", "How do you handle allergies and special diets?"], owner: "Contact", date: "Date", assumption: "The number of meals is an estimate. Assumed meal prices: {price}."},
  },
};
