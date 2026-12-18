package app.brookstream

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

/** A filter chip that opens a menu: shows "[label]: choice" once something other than the first option is picked. */
@Composable
fun <T> PickChip(label: String, options: List<Pair<T, String>>, value: T, pick: (T) -> Unit) {
    var open by remember { mutableStateOf(false) }
    val chosen = options.firstOrNull { it.first == value }
    val isDefault = chosen == null || chosen == options.first()
    Box {
        FilterChip(!isDefault, { open = true }, { Text(if (isDefault) label else chosen!!.second) },
            trailingIcon = { Icon(Icons.Filled.ArrowDropDown, null, Modifier.size(18.dp)) })
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            options.forEach { (v, name) -> DropdownMenuItem(text = { Text(name) }, onClick = { pick(v); open = false }) }
        }
    }
}

/** "3 d ago", "2 mo ago" for Unix seconds. */
fun agoShort(sec: Long): String {
    if (sec <= 0) return ""
    val d = (System.currentTimeMillis() / 1000 - sec) / 86400
    return when {
        d < 1 -> "today"
        d < 31 -> "${d} d ago"
        d < 365 -> "${d / 30} mo ago"
        else -> "${d / 365} y ago"
    }
}
