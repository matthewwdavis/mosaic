# A made-up plot whose PDF and SVG copies differ as R saves them: R's pdf() lays an italic label
# starting "P." out about 0.6 pt wider than svglite does, so in the PDF the longest label runs into
# the dashed line that, in the SVG, stands 0.4 pt clear of it. tests/test_preview_export.py and the
# editor self-test's "previewexport" part use it. Run from this folder: Rscript make_fixture.R
library(ggplot2)

# 1. Three made-up species labels, left-aligned at x = 0
labels.table <- data.frame(LABEL = c("P. sativum", "P. vulgaris", "P. coccineus"), Y = c(3, 2, 1))

# 2. A red dashed line just past the longest label as svglite measures it, the labels drawn over it
fig <- ggplot(labels.table) +
  geom_vline(xintercept = 0.639, linetype = "dashed", lineend = "round", linewidth = 0.25, colour = "red") +
  geom_text(aes(x = 0, y = Y, label = LABEL), hjust = 0, fontface = "italic", size = 5 / .pt, family = "Helvetica") +
  scale_x_continuous(limits = c(0, 1.2), expand = expansion(0)) +
  scale_y_continuous(limits = c(0.5, 3.5), expand = expansion(0)) +
  theme_classic(base_size = 6, base_family = "Helvetica") +
  theme(axis.text = element_text(size = 5), plot.margin = margin(1, 1, 1, 1),
        plot.background = element_rect(fill = NA, color = NA), panel.background = element_rect(fill = NA, color = NA))

# 3. Saved as PDF (pdf()), SVG (svglite) and PNG under one name
w <- 72 / 72; h <- 56 / 72   # (whole points: pdf() cuts a page down to them)
ggsave("species_labels.pdf", fig, width = w, height = h, bg = "transparent")
ggsave("species_labels.svg", fig, width = w, height = h, bg = "transparent")
ggsave("species_labels.png", fig, width = w, height = h, dpi = 300, bg = "transparent")
