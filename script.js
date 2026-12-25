
function toggleMenu() {
    const navigation = document.getElementById("navigation");

    if (navigation) {
        navigation.classList.toggle("active");
    }
}

// Automatically close mobile menu after navigation.
document.querySelectorAll("#navigation a").forEach(link => {
    link.addEventListener("click", () => {
        document.getElementById("navigation")?.classList.remove("active");
    });
});

// Confirm recipe deletion.
document.querySelectorAll(".delete-confirm").forEach(form => {
    form.addEventListener("submit", event => {
        if (!confirm("Are you sure you want to delete this recipe?")) {
            event.preventDefault();
        }
    });
});
