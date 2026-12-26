// Copyright 2026 DRACula contributors
// SPDX-License-Identifier: Apache-2.0
package dracula;

import java.awt.image.BufferedImage;
import java.util.List;
import javax.swing.SwingUtilities;

public class HardwareViewTest {
    public static void main(String[] args)throws Exception{
        SwingUtilities.invokeAndWait(()->{
            var panel=new Manager.PagePanel("hardware","Health overview","");
            var rows=List.of(
                new Manager.Record("SENSOR",new String[]{"Intake","Fans","420 RPM","critical","Lower critical","Lower critical 500 RPM","470,450,420","01h","RPM"}),
                new Manager.Record("SENSOR",new String[]{"Outlet","Fans","Disabled","unavailable","Unavailable","","","02h",""}),
                new Manager.Record("SENSOR",new String[]{"Room","Temperature","23 °C","ok","OK","Upper warning 42 °C","23,23","03h","°C"}));
            panel.loadRecords(rows,true);
            var view=panel.hardware;
            int[] refreshes={0};
            view.onRefresh(()->refreshes[0]++);
            if(view.autoRefresh.isSelected()||view.refreshTimer.isRunning())throw new AssertionError("timer default");
            if(view.refreshTimer.getDelay()!=60_000||view.refreshTimer.getInitialDelay()!=60_000)throw new AssertionError("interval");
            view.autoRefresh.doClick();
            if(view.refreshTimer.isRunning())throw new AssertionError("hidden overview");
            panel.addNotify();
            try{
                if(!view.refreshTimer.isRunning())throw new AssertionError("visible overview");
                var tick=view.refreshTimer.getActionListeners()[0];
                tick.actionPerformed(null);
                panel.setVisible(false);
                if(view.refreshTimer.isRunning())throw new AssertionError("timer not paused");
                tick.actionPerformed(null);
                panel.setVisible(true);
                if(!view.refreshTimer.isRunning())throw new AssertionError("timer not resumed");
                view.autoRefresh.doClick();
                tick.actionPerformed(null);
                if(view.refreshTimer.isRunning()||refreshes[0]!=1)throw new AssertionError("disabled timer");
            }finally{panel.removeNotify();}
            if(panel.table.getRowCount()!=3||panel.model.isCellEditable(0,2)||panel.apply.isVisible())throw new AssertionError("read-only table");
            if(!view.summary.getText().contains("1 critical")||!view.summary.getText().contains("1 unavailable"))throw new AssertionError("counts");
            panel.table.setRowSelectionInterval(0,0);
            panel.loadRecords(rows,true);
            if(panel.table.getSelectedRow()!=0)throw new AssertionError("lost selection");
            if(!view.details.getText().contains("500 RPM"))throw new AssertionError("limits");
            for(boolean dark:new boolean[]{true,false}){
                DesktopTheme.install(dark);
                for(int r=0;r<3;r++){
                    var cell=panel.table.prepareRenderer(panel.table.getCellRenderer(r,4),r,4);
                    cell.setSize(120,36);
                    var g=new BufferedImage(120,36,BufferedImage.TYPE_INT_RGB).createGraphics();
                    try{cell.paint(g);}finally{g.dispose();}
                }
            }
            view.group.setSelectedItem("Fans");
            if(panel.table.getRowCount()!=2)throw new AssertionError("group");
            view.alerts.doClick();
            if(panel.table.getRowCount()!=1)throw new AssertionError("alerts");
            view.filter("outlet");
            if(panel.table.getRowCount()!=0)throw new AssertionError("combined filters");
            view.alerts.doClick();
            panel.loadRecords(rows,false);
            if(panel.table.getRowCount()!=1||!"Fans".equals(view.group.getSelectedItem()))throw new AssertionError("filter on refresh");
            panel.loadRecords(List.of(),false);
            if(panel.table.getRowCount()!=0)throw new AssertionError("stale rows");
        });
        System.out.println("PASS read-only sensor table, thresholds, trends, filters and refresh");
    }
}
