package dev.focuslock.android.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.RoundRect
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.focuslock.android.core.Format
import dev.focuslock.android.data.api.MonthlyReportOut
import dev.focuslock.android.data.api.ReportDayOut
import dev.focuslock.android.data.api.ReportUnlockOut
import dev.focuslock.android.ui.theme.Amber500
import java.time.YearMonth
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.ceil

/**
 * The monthly report (spec 4.8), the same numbers as the dashboard's Report page. Read-only, so
 * it opens while the phone is locked too (Back or ← returns to the lock screen).
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ReportScreen(
    ui: ReportUi,
    onClose: () -> Unit,
    onMonth: (String) -> Unit,
    onRetry: () -> Unit,
) {
    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Monthly report") },
                navigationIcon = {
                    TextButton(onClick = onClose, modifier = Modifier.testTag("report-close")) {
                        Text("←", fontSize = 20.sp)
                    }
                },
            )
        },
    ) { padding ->
        Column(
            Modifier
                .fillMaxSize()
                .padding(padding)
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            val r = ui.data
            if (r != null) MonthPicker(r, ui.loading, onMonth)
            if (ui.error != null) {
                Banner(ui.error, MaterialTheme.colorScheme.errorContainer, Modifier.testTag("report-error"))
                OutlinedButton(onClick = onRetry) { Text("Try again") }
            }
            when {
                r != null -> ReportBody(r)
                ui.loading -> Box(Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator()
                }
            }
        }
    }
}

private val MONTH = DateTimeFormatter.ofPattern("MMMM yyyy", Locale.UK)
private val DAY_TIME = DateTimeFormatter.ofPattern("d MMM, HH:mm", Locale.UK)

private fun monthName(month: String) = MONTH.format(YearMonth.parse(month))
private fun shift(month: String, by: Long) = YearMonth.parse(month).plusMonths(by).toString()

@Composable
private fun MonthPicker(r: MonthlyReportOut, loading: Boolean, onMonth: (String) -> Unit) {
    val prev = shift(r.month, -1)
    val next = shift(r.month, 1)
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedButton(
            onClick = { onMonth(prev) }, enabled = !loading && prev >= r.firstMonth,
            modifier = Modifier.testTag("report-prev"),
        ) { Text("‹") }
        Text(
            monthName(r.month), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold,
            modifier = Modifier.weight(1f).testTag("report-month"),
            textAlign = TextAlign.Center,
        )
        OutlinedButton(
            onClick = { onMonth(next) }, enabled = !loading && next <= r.currentMonth,
            modifier = Modifier.testTag("report-next"),
        ) { Text("›") }
    }
    if (loading) LinearProgressIndicator(Modifier.fillMaxWidth())
}

@Composable
private fun ReportBody(r: MonthlyReportOut) {
    val zone = Format.zoneOrDefault(r.timezone)
    if (r.days.isEmpty()) {
        SectionCard(null) { Text("No study days in ${monthName(r.month)}.") }
        return
    }
    if (r.failsafeUnlocks.count > 0) {
        Banner(
            "⚠️ Failsafe unlocked the phone ${times(r.failsafeUnlocks.count)} this month " +
                "(no contact with the server for hours, e.g. Wi-Fi and data off).",
            Amber500.copy(alpha = 0.2f), Modifier.testTag("report-failsafe-banner"),
        )
    }
    val s = r.study
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Tile("Studied", Format.minutes(s.totalVerified), Modifier.weight(1f)) {
            s.dailyAverage?.let { "${Format.minutes(it)} a day on average" } ?: "No finished days yet"
        }
        Tile("Target met", "${r.target.metDays} / ${r.target.metDays + r.target.missedDays}", Modifier.weight(1f)) {
            "${r.target.missedDays} missed"
        }
    }
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Tile("New debt", Format.minutes(r.debt.newDebt), Modifier.weight(1f)) {
            "Carried over ${times(r.debt.timesCarriedOver)}"
        }
        Tile("Emergency unlocks", r.emergencyUnlocks.count.toString(), Modifier.weight(1f)) {
            "${r.failsafeUnlocks.count} failsafe"
        }
    }

    SectionCard("Hours per day") {
        DailyChart(r.days)
        if (s.bestDay != null && s.worstDay != null) {
            Text(
                "Best day ${Format.date(s.bestDay.studyDate)} (${Format.minutes(s.bestDay.verified)}), worst " +
                    "${Format.date(s.worstDay.studyDate)} (${Format.minutes(s.worstDay.verified)}). " +
                    "Today isn't counted until it ends.",
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }

    SectionCard("Debt") {
        Line(if (r.debt.owedIsCurrent) "Owed now" else "Owed at the end of the month", Format.minutes(r.debt.owed))
        Line("New debt (each missed minute once)", Format.minutes(r.debt.newDebt))
        Line("Days that ended with debt", r.debt.timesCarriedOver.toString())
        Line("Paid back", Format.minutes(r.debt.paidBack))
        Line("Over the cap (not enforced)", Format.minutes(r.debt.writtenOff))
    }

    SectionCard("Calls while locked") {
        Line("Blocked", r.calls.blockedTotal.toString())
        Line("  incoming, silenced", r.calls.incomingSilenced.toString(), muted = true)
        Line("  outgoing, not allowed", r.calls.outgoingBlocked.toString(), muted = true)
        Line("Contacts' repeat calls that rang", r.calls.contactsRangThrough.toString())
        Line("You called a contact", r.calls.contactsCalled.toString())
        Line("Emergency services", r.calls.emergencyServices.toString())
    }

    if (r.topActivities.isNotEmpty()) {
        SectionCard("Top apps and websites") {
            val most = r.topActivities.first().minutes.coerceAtLeast(1)
            val blue = chartColors().studied
            r.topActivities.forEach { a ->
                Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Text(
                            a.label + if (a.kind == "DOMAIN") "  (site)" else "", maxLines = 1,
                            overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f),
                            style = MaterialTheme.typography.bodyMedium,
                        )
                        Text(Format.minutes(a.minutes), style = MaterialTheme.typography.bodySmall)
                    }
                    Box(
                        Modifier
                            .fillMaxWidth(a.minutes.toFloat() / most)
                            .height(8.dp)
                            .background(blue, RoundedCornerShape(topEnd = 4.dp, bottomEnd = 4.dp)),
                    )
                }
            }
        }
    }

    UnlockList("Emergency unlocks", r.emergencyUnlocks.events, zone, withReason = true)
    UnlockList("Failsafe unlocks", r.failsafeUnlocks.events, zone, withReason = false)

    SectionCard("Days") {
        r.days.asReversed().forEach { d ->
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text(Format.date(d.studyDate), style = MaterialTheme.typography.bodyMedium)
                Text(
                    "${dayStatus(d)} · ${Format.hm(d.verified)} / ${Format.hm(d.required)}",
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
        }
    }
}

@Composable
private fun Tile(label: String, value: String, modifier: Modifier, detail: () -> String) {
    SectionCard(null, modifier) {
        Text(label, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(value, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold)
        Text(detail(), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
private fun Line(label: String, value: String, muted: Boolean = false) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(
            label, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f),
            color = if (muted) MaterialTheme.colorScheme.onSurfaceVariant else Color.Unspecified,
        )
        Text(value, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium)
    }
}

@Composable
private fun UnlockList(title: String, events: List<ReportUnlockOut>, zone: ZoneId, withReason: Boolean) {
    SectionCard("$title (${events.size})") {
        if (events.isEmpty()) {
            Text("None this month.", style = MaterialTheme.typography.bodyMedium)
        }
        events.forEach { e ->
            Column {
                val until = e.endsAt?.let { " – ${DAY_TIME.format(it.atZone(zone))}" } ?: " – still unlocked"
                Text(
                    DAY_TIME.format(e.startedAt.atZone(zone)) + until,
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                if (withReason && e.reason != null) Text(e.reason, style = MaterialTheme.typography.bodyMedium)
            }
        }
    }
}

private class ChartColors(val studied: Color, val required: Color, val grid: Color)

/** Same as the dashboard: categorical blue and orange, checked for colour blindness, per theme. */
@Composable
private fun chartColors(): ChartColors = if (isSystemInDarkTheme()) {
    ChartColors(Color(0xFF3987E5), Color(0xFFD95926), Color(0xFF1E293B))
} else {
    ChartColors(Color(0xFF2A78D6), Color(0xFFEB6834), Color(0xFFE2E8F0))
}

/** Columns: hours studied. Step line: hours required. Ticks every 2 h. */
@Composable
private fun DailyChart(days: List<ReportDayOut>) {
    val c = chartColors()
    val ink = MaterialTheme.colorScheme.onSurfaceVariant
    val measurer = rememberTextMeasurer()
    val tickStyle = TextStyle(fontSize = 10.sp, color = ink)
    val topHours = maxOf(2, ceil(days.maxOf { maxOf(it.verified, it.required) } / 120.0).toInt() * 2)
    Row(horizontalArrangement = Arrangement.spacedBy(16.dp), verticalAlignment = Alignment.CenterVertically) {
        Key(c.studied, "Studied", square = true)
        Key(c.required, "Required", square = false)
    }
    Canvas(
        Modifier
            .fillMaxWidth()
            .height(170.dp)
            .testTag("report-chart")
            .semantics {
                contentDescription = "Hours studied per day against hours required, " +
                    "${days.size} days. The days are listed below."
            },
    ) {
        val axis = 32.dp.toPx()
        val pad = 6.dp.toPx() // room for the top tick label
        val plotW = size.width - axis
        val plotH = size.height - pad
        fun y(minutes: Int) = pad + plotH * (1f - minutes / (topHours * 60f))
        for (h in 0..topHours step 2) {
            val gy = y(h * 60)
            drawLine(c.grid, Offset(axis, gy), Offset(size.width, gy), strokeWidth = 1.dp.toPx())
            val label = measurer.measure("$h h", tickStyle)
            drawText(label, topLeft = Offset(0f, gy - label.size.height / 2f))
        }
        val slot = plotW / days.size
        val barWidth = minOf(slot - 2.dp.toPx(), 24.dp.toPx()).coerceAtLeast(1f)
        val corner = CornerRadius(minOf(4.dp.toPx(), barWidth / 2))
        days.forEachIndexed { i, d ->
            if (d.verified <= 0) return@forEachIndexed
            val left = axis + i * slot + (slot - barWidth) / 2
            // Rounded at the data end, square at the baseline.
            val bar = RoundRect(
                Rect(left, y(d.verified), left + barWidth, y(0)),
                topLeft = corner, topRight = corner,
            )
            drawPath(Path().apply { addRoundRect(bar) }, c.studied)
        }
        val path = Path()
        days.forEachIndexed { i, d ->
            val yy = y(d.required)
            if (i == 0) path.moveTo(axis, yy) else path.lineTo(axis + i * slot, yy)
            path.lineTo(axis + (i + 1) * slot, yy)
        }
        drawPath(path, c.required, style = Stroke(width = 2.dp.toPx(), join = StrokeJoin.Round))
    }
    Row(Modifier.fillMaxWidth().padding(start = 32.dp), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(Format.date(days.first().studyDate), fontSize = 10.sp, color = ink)
        if (days.size > 1) Text(Format.date(days.last().studyDate), fontSize = 10.sp, color = ink)
    }
}

@Composable
private fun Key(color: Color, label: String, square: Boolean) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Box(
            Modifier
                .size(width = if (square) 10.dp else 14.dp, height = if (square) 10.dp else 2.dp)
                .background(color, RoundedCornerShape(2.dp)),
        )
        Text(label, style = MaterialTheme.typography.bodySmall)
    }
}

private fun dayStatus(d: ReportDayOut) = when {
    !d.finished && d.status == "MET" -> "Met (today)"
    !d.finished -> "Today"
    d.status == "MET" -> "Met"
    else -> "Missed"
}

private fun times(n: Int) = if (n == 1) "once" else "$n times"
