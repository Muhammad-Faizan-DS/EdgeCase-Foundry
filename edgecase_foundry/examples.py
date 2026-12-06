"""Example system descriptions offered in the UI."""

EXAMPLES: dict[str, str] = {
    "University attendance (ID cards)": (
        "A university attendance system that records attendance using student ID cards. "
        "Each classroom has a card reader at the door. Students tap their RFID card when they enter; "
        "the reader sends the student ID and timestamp to a central server over the campus Wi-Fi. "
        "Attendance for a lecture is open from 10 minutes before the start time until 15 minutes after; "
        "students who scan later are marked late. Teachers log in to a web portal to view attendance, "
        "correct mistakes and export monthly reports. Students below 75% attendance receive an email warning."
    ),
    "E-commerce checkout": (
        "An online store web app where customers add products to a cart, apply discount codes, "
        "enter a shipping address and pay by credit card through a third-party payment gateway. "
        "Stock quantity is reduced when an order is paid. Customers receive an order confirmation email "
        "and can cancel an order within 1 hour for a full refund."
    ),
    "Clinic appointment booking": (
        "A mobile app for a medical clinic. Patients register with their phone number and an OTP, "
        "then book 20-minute appointment slots with a chosen doctor. Each slot can only be booked by one patient. "
        "Patients can reschedule up to 24 hours before the appointment. The app sends SMS reminders "
        "the day before. Doctors mark appointments as completed or no-show."
    ),
    "Online exam portal": (
        "A web-based exam system for a college. Students log in, start a timed exam of 40 multiple-choice "
        "questions, and answers are auto-saved every 30 seconds. The exam auto-submits when the timer ends. "
        "Teachers upload questions from a CSV file and results are published after the exam window closes."
    ),
}
